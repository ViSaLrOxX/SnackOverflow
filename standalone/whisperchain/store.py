import json
import os
import sqlite3
import threading
import time
import uuid
import weakref
from typing import Any

MAX_STEPS = 6


class StorageUnavailable(Exception):
    """The request needs data in a database that cannot be reached."""


def _loads(raw):
    return json.loads(raw, parse_constant=lambda _: 0)


class Store:
    db: Any

    def __init__(self, data_dir):
        self.dir = data_dir
        os.makedirs(os.path.join(data_dir, "audio"), exist_ok=True)
        self.db = sqlite3.connect(os.path.join(data_dir, "whisperchain.db"), check_same_thread=False)
        weakref.finalize(self, self.db.close)
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript("""
            create table if not exists sessions(id text primary key, created real, doc text not null);
            create table if not exists docs(kind text, id text, created real, doc text not null, primary key(kind, id));
            create table if not exists egress(id integer primary key autoincrement, session text, ts real, service text, purpose text, bytes integer);
            """)
            self.db.commit()

    def create(self, doc):
        sid = uuid.uuid4().hex[:12]
        doc["id"] = sid
        with self.lock:
            self.db.execute("insert into sessions values(?,?,?)", (sid, time.time(), json.dumps(doc)))
            self.db.commit()
        return doc

    def get(self, sid):
        with self.lock:
            row = self.db.execute("select doc from sessions where id=?", (sid,)).fetchone()
        return _loads(row[0]) if row else None

    def save(self, doc):
        with self.lock:
            self.db.execute("update sessions set doc=? where id=?", (json.dumps(doc), doc["id"]))
            self.db.commit()

    def list(self):
        with self.lock:
            rows = self.db.execute("select doc from sessions order by created desc limit 50").fetchall()
        return [_loads(r[0]) for r in rows]

    def log_egress(self, sid, service, purpose, nbytes):
        with self.lock:
            self.db.execute("insert into egress(session,ts,service,purpose,bytes) values(?,?,?,?,?)",
                            (sid, time.time(), service, purpose, nbytes))
            self.db.commit()

    def egress(self, sid):
        with self.lock:
            rows = self.db.execute("select ts,service,purpose,bytes from egress where session=? order by id", (sid,)).fetchall()
        return [{"ts": r[0], "service": r[1], "purpose": r[2], "bytes": r[3]} for r in rows]

    def audio_path(self, sid, step):
        return os.path.join(self.dir, "audio", "%s_%d.bin" % (sid, step))

    def save_audio(self, sid, step, data):
        with open(self.audio_path(sid, step), "wb") as f:
            f.write(data)

    def load_audio(self, sid, step):
        p = self.audio_path(sid, step)
        if not os.path.exists(p):
            return None
        with open(p, "rb") as f:
            return f.read()

    def delete_session(self, sid):
        try:
            with self.lock:
                self.db.execute("delete from sessions where id=?", (sid,))
                self.db.execute("delete from egress where session=?", (sid,))
                for kind, did, raw in self.db.execute("select kind, id, doc from docs").fetchall():
                    try:
                        if json.loads(raw).get("session") == sid:
                            self.db.execute("delete from docs where kind=? and id=?", (kind, did))
                    except ValueError:
                        pass
                self.db.commit()
        finally:
            for i in range(MAX_STEPS):
                try:
                    os.remove(self.audio_path(sid, i))
                except OSError:
                    pass

    def doc_put(self, kind, did, doc):
        with self.lock:
            self.db.execute("insert or replace into docs values(?,?,coalesce((select created from docs where kind=? and id=?),?),?)",
                            (kind, did, kind, did, time.time(), json.dumps(doc)))
            self.db.commit()

    def doc_get(self, kind, did):
        with self.lock:
            row = self.db.execute("select doc from docs where kind=? and id=?", (kind, did)).fetchone()
        return json.loads(row[0]) if row else None

    def room_for_session(self, sid):
        with self.lock:
            row = self.db.execute("select doc from docs where kind='room' and json_extract(doc, '$.session')=?", (sid,)).fetchone()
        return json.loads(row[0]) if row else None

    def doc_list(self, kind, limit=200):
        """Newest first. A limit of None lists every document of the kind."""
        with self.lock:
            rows = self.db.execute("select doc from docs where kind=? order by created desc limit ?",
                                   (kind, -1 if limit is None else limit)).fetchall()
        return [json.loads(r[0]) for r in rows]

