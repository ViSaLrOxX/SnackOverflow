import json
import os
import threading
import time
import uuid
import weakref

import psycopg
from psycopg.types.json import Jsonb

from .arena import merge_profile
from .store import MAX_STEPS, StorageUnavailable, Store, _loads


class PgStore(Store):
    def __init__(self, data_dir, url):
        self.dir = data_dir
        os.makedirs(os.path.join(data_dir, "audio"), exist_ok=True)
        self.lock = threading.Lock()
        self.url = url
        self.db = None
        self.connect()
        self.hypertables = False
        with self.lock:
            self.db.execute("create table if not exists wc_sessions(id text primary key, created double precision, doc jsonb not null)")
            self.db.execute("create table if not exists wc_docs(kind text, id text, created double precision, doc jsonb not null, primary key(kind, id))")
            self.db.execute("create table if not exists wc_steps(session text, step integer, ts timestamptz not null default now(), text text, status jsonb)")
            self.db.execute("create table if not exists wc_egress(session text, ts timestamptz not null default now(), service text, purpose text, bytes integer)")
            self.db.execute("create index if not exists wc_steps_session on wc_steps(session, step)")
            self.db.execute("create index if not exists wc_egress_session on wc_egress(session, ts)")
            try:
                have = self.db.execute("select 1 from pg_extension where extname='timescaledb'").fetchone()
                if have:
                    self.db.execute("select create_hypertable('wc_egress','ts',if_not_exists=>true,migrate_data=>true)")
                    self.db.execute("select create_hypertable('wc_steps','ts',if_not_exists=>true,migrate_data=>true)")
                    self.hypertables = True
            except psycopg.Error:
                self.hypertables = False

    def connect(self):
        if self.db is not None:
            try:
                self.db.close()
            except Exception:
                pass
        self.db = psycopg.connect(self.url, autocommit=True, connect_timeout=15)
        weakref.finalize(self, self.db.close)

    def create(self, doc):
        sid = uuid.uuid4().hex[:12]
        doc["id"] = sid
        with self.lock:
            self.db.execute("insert into wc_sessions values(%s,%s,%s)", (sid, time.time(), Jsonb(doc)))
        return doc

    def get(self, sid):
        with self.lock:
            row = self.db.execute("select doc from wc_sessions where id=%s", (sid,)).fetchone()
        return row[0] if row else None

    def save(self, doc):
        with self.lock:
            with self.db.transaction():
                self.db.execute("update wc_sessions set doc=%s where id=%s", (Jsonb(doc), doc["id"]))
                steps = doc.get("steps")
                if isinstance(steps, list):
                    self.db.execute("delete from wc_steps where session=%s", (doc["id"],))
                    for i, st in enumerate(steps):
                        if isinstance(st, dict):
                            text = st.get("transcript") if isinstance(st.get("transcript"), str) else ""
                            self.db.execute("insert into wc_steps(session,step,text,status) values(%s,%s,%s,%s)",
                                            (doc["id"], i, text, Jsonb({"source": st.get("source"), "duration": st.get("duration")})))

    def list(self):
        with self.lock:
            rows = self.db.execute("select doc from wc_sessions order by created desc limit 50").fetchall()
        return [r[0] for r in rows]

    def log_egress(self, sid, service, purpose, nbytes):
        with self.lock:
            self.db.execute("insert into wc_egress(session,service,purpose,bytes) values(%s,%s,%s,%s)", (sid, service, purpose, nbytes))

    def egress(self, sid):
        with self.lock:
            rows = self.db.execute("select extract(epoch from ts),service,purpose,bytes from wc_egress where session=%s order by ts", (sid,)).fetchall()
        return [{"ts": float(r[0]), "service": r[1], "purpose": r[2], "bytes": r[3]} for r in rows]

    def delete_session(self, sid):
        try:
            with self.lock:
                with self.db.transaction():
                    self.db.execute("delete from wc_sessions where id=%s", (sid,))
                    self.db.execute("delete from wc_egress where session=%s", (sid,))
                    self.db.execute("delete from wc_steps where session=%s", (sid,))
                    self.db.execute("delete from wc_docs where doc->>'session'=%s", (sid,))
        finally:
            for i in range(MAX_STEPS):
                try:
                    os.remove(self.audio_path(sid, i))
                except OSError:
                    pass

    def doc_put(self, kind, did, doc):
        with self.lock:
            self.db.execute(
                "insert into wc_docs values(%s,%s,%s,%s) on conflict(kind,id) do update set doc=excluded.doc",
                (kind, did, time.time(), Jsonb(doc)))

    def doc_get(self, kind, did):
        with self.lock:
            row = self.db.execute("select doc from wc_docs where kind=%s and id=%s", (kind, did)).fetchone()
        return row[0] if row else None

    def room_for_session(self, sid):
        with self.lock:
            row = self.db.execute("select doc from wc_docs where kind='room' and doc->>'session'=%s", (sid,)).fetchone()
        return row[0] if row else None

    def doc_list(self, kind, limit=200):
        with self.lock:
            rows = self.db.execute("select doc from wc_docs where kind=%s order by created desc limit %s", (kind, limit)).fetchall()
        return [r[0] for r in rows]

    def restore_session(self, doc, created):
        with self.lock:
            self.db.execute("insert into wc_sessions values(%s,%s,%s) on conflict(id) do nothing", (doc["id"], created, Jsonb(doc)))
        self.save(doc)

    def restore_egress(self, sid, ts, service, purpose, nbytes):
        with self.lock:
            self.db.execute("insert into wc_egress(session,ts,service,purpose,bytes) values(%s,to_timestamp(%s),%s,%s,%s)",
                            (sid, ts, service, purpose, nbytes))

    def info(self):
        return {"backend": "tiger", "hypertables": self.hypertables}


class FallbackStore(Store):
    """The SQLite store used while Tiger cannot be reached. What is written here is listed in an outbox,
    which copy_back sends to Tiger at the next start that reaches it. A chain read from Tiger is not
    in this store yet, so saving adds it."""

    def __init__(self, data_dir):
        super().__init__(data_dir)
        with self.lock:
            self.db.execute("create table if not exists outbox(kind text, id text, remote integer not null, primary key(kind, id))")
            self.db.commit()

    def _note(self, kind, ident, remote=False):
        with self.lock:
            self.db.execute("insert or ignore into outbox values(?,?,?)", (kind, str(ident), int(remote)))
            self.db.commit()

    def create(self, doc):
        doc = super().create(doc)
        self._note("session", doc["id"])
        return doc

    def save(self, doc):
        known = self.get(doc["id"]) is not None
        with self.lock:
            self.db.execute("insert into sessions values(?,?,?) on conflict(id) do update set doc=excluded.doc",
                            (doc["id"], time.time(), json.dumps(doc)))
            self.db.commit()
        self._note("session", doc["id"], remote=not known)

    def doc_put(self, kind, did, doc):
        super().doc_put(kind, did, doc)
        self._note("doc:" + kind, did)

    def log_egress(self, sid, service, purpose, nbytes):
        with self.lock:
            row = self.db.execute("insert into egress(session,ts,service,purpose,bytes) values(?,?,?,?,?)",
                                  (sid, time.time(), service, purpose, nbytes)).lastrowid
            self.db.commit()
        self._note("egress", row)

    def delete_session(self, sid):
        with self.lock:
            held = self.db.execute("select 1 from sessions where id=?", (sid,)).fetchone()
            remote = self.db.execute("select 1 from outbox where kind='session' and id=? and remote=1", (sid,)).fetchone()
        if not held or remote:
            raise StorageUnavailable("the database cannot be reached, so this chain was not deleted. "
                                     "Restart with the database reachable and delete it again")
        super().delete_session(sid)
        with self.lock:
            self.db.execute("delete from outbox where kind='session' and id=?", (sid,))
            self.db.commit()

    def copy_back(self, target):
        """Moves everything in the outbox to the target store and returns how many records went."""
        with self.lock:
            waiting = self.db.execute("select kind, id from outbox order by rowid").fetchall()
        moved = 0
        values: tuple
        for kind, ident in waiting:
            if kind == "session":
                where, values = "sessions where id=?", (ident,)
                row = self._row("select doc, created from " + where, values)
                if row:
                    target.restore_session(_loads(row[0]), row[1])
            elif kind == "egress":
                where, values = "egress where id=?", (int(ident),)
                row = self._row("select session, ts, service, purpose, bytes from " + where, values)
                if row:
                    target.restore_egress(*row)
            else:
                name = kind.partition(":")[2]
                where, values = "docs where kind=? and id=?", (name, ident)
                row = self._row("select doc from " + where, values)
                if row:
                    doc = json.loads(row[0])
                    kept = target.doc_get(name, ident) if name == "profile" else None
                    target.doc_put(name, ident, merge_profile(kept, doc) if kept else doc)
            with self.lock:
                self.db.execute("delete from " + where, values)
                self.db.execute("delete from outbox where kind=? and id=?", (kind, ident))
                self.db.commit()
            moved += bool(row)
        return moved

    def _row(self, query, values):
        with self.lock:
            return self.db.execute(query, values).fetchone()


class ResilientStore:
    def __init__(self, primary, data_dir, log=None):
        self.impl = primary
        self.data_dir = data_dir
        self.log = log or (lambda m: None)

    def __getattr__(self, name):
        attr = getattr(self.impl, name)
        if not callable(attr):
            return attr

        def call(*a, **k):
            impl = self.impl
            try:
                return getattr(impl, name)(*a, **k)
            except (psycopg.OperationalError, psycopg.InterfaceError):
                if not isinstance(impl, PgStore):
                    raise
            try:
                impl.connect()
                return getattr(impl, name)(*a, **k)
            except (psycopg.OperationalError, psycopg.InterfaceError):
                pass
            self.log("storage: lost the Tiger connection, switching to SQLite. Sessions kept in Tiger will not show here until you "
                     "restart with it reachable, and changes made until then are copied to Tiger at that start")
            self.impl = FallbackStore(self.data_dir)
            return getattr(self.impl, name)(*a, **k)

        return call


def copy_back(data_dir, target, log=None):
    """Sends what was written while Tiger was unreachable. Anything that fails stays for the next start."""
    say = log or (lambda m: None)
    try:
        moved = FallbackStore(data_dir).copy_back(target)
    except Exception as e:
        say("storage: could not copy the changes kept in SQLite to Tiger (%s), they will be tried again at the next start" % type(e).__name__)
        return
    if moved:
        say("storage: copied %d record(s) kept in SQLite to Tiger" % moved)


def open_store(data_dir, url=None, log=None):
    url = url if url is not None else os.environ.get("TIGER_DATABASE_URL", "").strip()
    if url:
        try:
            primary = PgStore(data_dir, url)
        except Exception as e:
            if log:
                log("storage: Tiger connection failed (%s), using SQLite. Changes are copied to Tiger at the next start that reaches it"
                    % type(e).__name__)
            return FallbackStore(data_dir)
        if log:
            log("storage: Tiger Cloud Postgres%s" % (" with hypertables" if primary.hypertables else ""))
        copy_back(data_dir, primary, log)
        return ResilientStore(primary, data_dir, log)
    return Store(data_dir)
