import json
import os
import threading
import time
import uuid

import psycopg
from psycopg.types.json import Jsonb

from .store import Store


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
        with self.lock:
            with self.db.transaction():
                self.db.execute("delete from wc_sessions where id=%s", (sid,))
                self.db.execute("delete from wc_egress where session=%s", (sid,))
                self.db.execute("delete from wc_steps where session=%s", (sid,))
                self.db.execute("delete from wc_docs where doc->>'session'=%s", (sid,))
        for i in range(0, 6):
            p = self.audio_path(sid, i)
            if os.path.exists(p):
                os.remove(p)

    def doc_put(self, kind, did, doc):
        with self.lock:
            self.db.execute(
                "insert into wc_docs values(%s,%s,%s,%s) on conflict(kind,id) do update set doc=excluded.doc",
                (kind, did, time.time(), Jsonb(doc)))

    def doc_get(self, kind, did):
        with self.lock:
            row = self.db.execute("select doc from wc_docs where kind=%s and id=%s", (kind, did)).fetchone()
        return row[0] if row else None

    def doc_list(self, kind, limit=200):
        with self.lock:
            rows = self.db.execute("select doc from wc_docs where kind=%s order by created desc limit %s", (kind, limit)).fetchall()
        return [r[0] for r in rows]

    def info(self):
        return {"backend": "tiger", "hypertables": self.hypertables}


class FallbackStore(Store):
    """The SQLite store used after Tiger is lost. A chain read from Tiger is not in it yet, so saving adds it."""

    def save(self, doc):
        with self.lock:
            self.db.execute("insert into sessions values(?,?,?) on conflict(id) do update set doc=excluded.doc",
                            (doc["id"], time.time(), json.dumps(doc)))
            self.db.commit()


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
            self.log("storage: lost the Tiger connection, switching to SQLite. Sessions kept in Tiger will not show here until you restart with it reachable")
            self.impl = FallbackStore(self.data_dir)
            return getattr(self.impl, name)(*a, **k)

        return call


def open_store(data_dir, url=None, log=None):
    url = url if url is not None else os.environ.get("TIGER_DATABASE_URL", "").strip()
    if url:
        try:
            s = ResilientStore(PgStore(data_dir, url), data_dir, log)
            if log:
                log("storage: Tiger Cloud Postgres%s" % (" with hypertables" if s.hypertables else ""))
            return s
        except ImportError:
            if log:
                log("storage: TIGER_DATABASE_URL is set but psycopg is not installed, using SQLite (pip install 'psycopg[binary]')")
        except Exception as e:
            if log:
                log("storage: Tiger connection failed (%s), using SQLite" % type(e).__name__)
    return Store(data_dir)
