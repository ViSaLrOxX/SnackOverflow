import os
import tempfile
import unittest

try:
    import psycopg
except ImportError:
    psycopg = None

try:
    import pgserver
except ImportError:
    pgserver = None


@unittest.skipIf(psycopg is None, "psycopg not installed")
class PgStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = None
        cls.url = os.environ.get("TEST_PG_URL", "")
        if not cls.url and pgserver is not None:
            cls.tmp = tempfile.mkdtemp()
            cls.server = pgserver.get_server(cls.tmp)
            cls.url = cls.server.get_uri()
        if not cls.url:
            raise unittest.SkipTest("no postgres available")

    @classmethod
    def tearDownClass(cls):
        if cls.server is not None:
            cls.server.cleanup()

    def setUp(self):
        from whisperchain.store_pg import PgStore
        self.dir = tempfile.mkdtemp()
        self.store = PgStore(self.dir, self.url)

    def test_session_roundtrip(self):
        doc = self.store.create({"title": "t", "steps": [{"transcript": "one", "source": "mic", "duration": 3}, {"transcript": "two"}]})
        got = self.store.get(doc["id"])
        self.assertEqual(got["title"], "t")
        got["title"] = "u"
        self.store.save(got)
        self.assertEqual(self.store.get(doc["id"])["title"], "u")
        self.assertIn(doc["id"], [d["id"] for d in self.store.list()])
        rows = self.store.db.execute("select step,text from wc_steps where session=%s order by step", (doc["id"],)).fetchall()
        self.assertEqual(rows, [(0, "one"), (1, "two")])
        self.store.delete_session(doc["id"])
        self.assertIsNone(self.store.get(doc["id"]))

    def test_egress_and_docs(self):
        doc = self.store.create({"title": "e"})
        self.store.log_egress(doc["id"], "gemini", "analyse", 120)
        self.store.log_egress(doc["id"], "groq", "transcribe", 5)
        rows = self.store.egress(doc["id"])
        self.assertEqual([r["service"] for r in rows], ["gemini", "groq"])
        self.assertEqual(rows[0]["bytes"], 120)
        self.store.doc_put("room", "ABCD", {"code": "ABCD", "n": 1})
        self.store.doc_put("room", "ABCD", {"code": "ABCD", "n": 2})
        self.assertEqual(self.store.doc_get("room", "ABCD")["n"], 2)
        self.assertEqual(len(self.store.doc_list("room")) >= 1, True)
        self.assertIsNone(self.store.doc_get("room", "NOPE"))

    def test_lookup_finds_a_room_by_session_id(self):
        doc = self.store.create({"title": "Old room"})
        room = {"code": "OLD123", "session": doc["id"]}
        self.store.doc_put("room", room["code"], room)
        self.assertEqual(self.store.room_for_session(doc["id"]), room)
        self.assertIsNone(self.store.room_for_session("missing"))
        self.store.delete_session(doc["id"])

    def test_audio_stays_local(self):
        self.store.save_audio("sid", 0, b"abc")
        self.assertEqual(self.store.load_audio("sid", 0), b"abc")
        self.assertTrue(os.path.exists(os.path.join(self.dir, "audio", "sid_0.bin")))


    def test_save_is_atomic(self):
        doc = self.store.create({"title": "a", "steps": [{"transcript": "one"}, {"transcript": "two"}]})
        self.store.save(doc)
        real = self.store.db

        class Flaky:
            n = 0

            def __getattr__(self, name):
                return getattr(real, name)

            def execute(self, q, *a):
                if "insert into wc_steps" in q:
                    Flaky.n += 1
                    if Flaky.n == 2:
                        raise RuntimeError("interrupted")
                return real.execute(q, *a)

        self.store.db = Flaky()
        doc["title"] = "b"
        doc["steps"] = [{"transcript": "x"}, {"transcript": "y"}, {"transcript": "z"}]
        with self.assertRaises(RuntimeError):
            self.store.save(doc)
        self.store.db = real
        self.assertEqual(self.store.get(doc["id"])["title"], "a")
        rows = real.execute("select text from wc_steps where session=%s order by step", (doc["id"],)).fetchall()
        self.assertEqual(rows, [("one",), ("two",)])

    def test_reconnects_once_after_a_dropped_connection(self):
        from whisperchain.store_pg import ResilientStore
        msgs = []
        rs = ResilientStore(self.store, self.dir, msgs.append)
        doc = rs.create({"title": "r"})
        self.store.db.close()
        self.assertEqual(rs.get(doc["id"])["title"], "r")
        self.assertIs(rs.impl, self.store)
        self.assertEqual(msgs, [])

    def test_falls_back_to_sqlite_when_the_database_goes_away(self):
        from whisperchain.store import Store
        from whisperchain.store_pg import ResilientStore
        msgs = []
        rs = ResilientStore(self.store, self.dir, msgs.append)
        self.store.db.close()
        self.store.url = "postgres://x:y@127.0.0.1:1/z"
        doc = rs.create({"title": "after"})
        self.assertIsInstance(rs.impl, Store)
        self.assertEqual(rs.get(doc["id"])["title"], "after")
        self.assertEqual(len([m for m in msgs if "switching to SQLite" in m]), 1)

    def test_changes_made_while_it_was_away_are_copied_back(self):
        from whisperchain import store_pg
        held = self.store.create({"title": "before", "steps": [{"transcript": "one"}]})
        away = store_pg.FallbackStore(self.dir)
        away.save(dict(held, title="during", steps=[{"transcript": "two"}]))
        made = away.create({"title": "new", "steps": [{"transcript": "three"}]})
        away.log_egress(made["id"], "gemini", "analyse", 7)
        away.doc_put("room", "COPY", {"code": "COPY", "session": made["id"]})
        with self.assertRaises(store_pg.StorageUnavailable):
            away.delete_session(held["id"])
        messages = []
        opened = store_pg.open_store(self.dir, self.url, messages.append)
        self.assertIn("copied 4 record(s)", messages[-1])
        self.assertEqual(opened.get(held["id"])["title"], "during")
        self.assertEqual(opened.get(made["id"])["title"], "new")
        self.assertEqual([(r["service"], r["bytes"]) for r in opened.egress(made["id"])], [("gemini", 7)])
        self.assertEqual(opened.doc_get("room", "COPY")["session"], made["id"])
        rows = opened.impl.db.execute("select text from wc_steps where session=%s", (held["id"],)).fetchall()
        self.assertEqual(rows, [("two",)])
        for doc in (held, made):
            opened.delete_session(doc["id"])
        opened.impl.db.close()

    def test_delete_removes_docs_that_point_at_the_session(self):
        doc = self.store.create({"title": "d"})
        self.store.doc_put("room", "ZZZ1", {"code": "ZZZ1", "session": doc["id"]})
        self.store.doc_put("room", "ZZZ2", {"code": "ZZZ2", "session": "other"})
        self.store.delete_session(doc["id"])
        self.assertIsNone(self.store.doc_get("room", "ZZZ1"))
        self.assertIsNotNone(self.store.doc_get("room", "ZZZ2"))


class SqliteDeleteTests(unittest.TestCase):
    def test_delete_removes_docs_that_point_at_the_session(self):
        from whisperchain.store import Store
        st = Store(tempfile.mkdtemp())
        doc = st.create({"title": "d"})
        st.doc_put("room", "AAA1", {"code": "AAA1", "session": doc["id"]})
        st.doc_put("room", "AAA2", {"code": "AAA2", "session": "other"})
        st.delete_session(doc["id"])
        self.assertIsNone(st.doc_get("room", "AAA1"))
        self.assertIsNotNone(st.doc_get("room", "AAA2"))


class FactoryTests(unittest.TestCase):
    def test_falls_back_to_sqlite_when_unreachable(self):
        if psycopg is None:
            self.skipTest("psycopg not installed")
        from whisperchain.store import Store
        from whisperchain import store_pg
        msgs = []
        s = store_pg.open_store(tempfile.mkdtemp(), url="postgres://x:y@127.0.0.1:1/z", log=msgs.append)
        self.assertIsInstance(s, Store)
        self.assertTrue(any("using SQLite" in m for m in msgs))

    def test_default_is_sqlite(self):
        from whisperchain import server
        from whisperchain.store import Store
        old = os.environ.pop("TIGER_DATABASE_URL", None)
        try:
            self.assertIsInstance(server.open_store(tempfile.mkdtemp()), Store)
        finally:
            if old is not None:
                os.environ["TIGER_DATABASE_URL"] = old


if __name__ == "__main__":
    unittest.main()
