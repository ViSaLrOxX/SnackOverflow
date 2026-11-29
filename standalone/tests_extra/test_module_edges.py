import json
import os
import runpy
import sys
import tempfile
import types
import unittest
from unittest import mock

from whisperchain import agent, cloud, dashboard, dotenv, engine, evidence, lecture, server
from whisperchain.store import Store

KEYS = ["GEMINI_API_KEY", "ELEVENLABS_API_KEY", "ELEVENLABS_AGENT_ID", "OPENROUTER_API_KEY", "GROQ_API_KEY",
        "MISTRAL_API_KEY", "COHERE_API_KEY", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "WHISPER_OFFLINE_ONLY",
        "WHISPER_ENGINE_URL", "WHISPER_NO_DOTENV", "WHISPER_GEMINI_FALLBACK_MODEL"]


def reply(body):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return mock.patch.object(cloud, "http", return_value=(200, {}, raw))


def chat(text):
    return {"choices": [{"message": {"content": text}}]}


def gemini(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


class CleanEnv(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {}, clear=False)
        patch.start()
        self.addCleanup(patch.stop)
        for name in KEYS:
            os.environ.pop(name, None)

    def keys(self):
        for name in KEYS[:9]:
            os.environ[name] = "k-" + name.lower()


class Providers(CleanEnv):
    def refused(self, call, message):
        with self.assertRaises(cloud.CloudError) as caught:
            call()
        self.assertIn(message, str(caught.exception))

    def test_nothing_is_called_without_a_key(self):
        for call, name in [(lambda: cloud.gemini_text("x"), "gemini"),
                           (lambda: cloud.openrouter_generate("x", False), "openrouter"),
                           (lambda: cloud.groq_generate("x", False), "groq"),
                           (lambda: cloud.mistral_generate("x", False), "mistral"),
                           (lambda: cloud.cloudflare_generate("x", False), "cloudflare"),
                           (lambda: cloud.cohere_embed(["x"], "search_document"), "cohere"),
                           (lambda: cloud.eleven_scribe(b"a", "audio/webm"), "elevenlabs"),
                           (lambda: cloud.eleven_tts("x"), "elevenlabs"),
                           (lambda: cloud.eleven_json("/x", {}), "elevenlabs"),
                           (lambda: cloud.eleven_signed_url(), "elevenlabs agent")]:
            with mock.patch.object(cloud, "http") as http:
                self.refused(call, name + " not configured")
                http.assert_not_called()

    def test_unreadable_replies(self):
        self.keys()
        for call, message in [(lambda: cloud.gemini_text("x"), "unreadable gemini"),
                              (lambda: cloud.openrouter_generate("x", False), "unreadable openrouter"),
                              (lambda: cloud.groq_generate("x", False), "unreadable groq"),
                              (lambda: cloud.cohere_embed(["x"], "search_document"), "unreadable cohere"),
                              (lambda: cloud.eleven_scribe(b"a", None), "unreadable elevenlabs transcription"),
                              (lambda: cloud.eleven_json("/x", {}), "unreadable elevenlabs response"),
                              (lambda: cloud.eleven_signed_url("a"), "unreadable signed url")]:
            with reply(b"not json"):
                self.refused(call, message)
        for call in (lambda: cloud.openrouter_generate("x", False), lambda: cloud.mistral_generate("x", False)):
            with reply(chat("  ")):
                self.refused(call, "empty")
        with reply({"embeddings": {"float": []}}):
            self.refused(lambda: cloud.cohere_embed(["x"], "search_document"), "wrong number")

    def test_fenced_json(self):
        self.keys()
        fenced = '```json\n{"a": 1}\n```'
        self.assertEqual(cloud.parse_json_text(fenced), {"a": 1})
        self.assertEqual(cloud.parse_json_text('```\n{"a": 1}\n```'), {"a": 1})
        self.refused(lambda: cloud.parse_json_text("hello"), "did not return json")
        for text in (fenced, '```\n{"a": 1}\n```'):
            with reply(gemini(text)):
                self.assertEqual(cloud.gemini_json("x"), {"a": 1})
        with reply(gemini("hello")):
            self.refused(lambda: cloud.gemini_json("x"), "gemini did not return json")

    def test_each_provider_is_routed(self):
        self.keys()
        for name in ("openrouter", "groq", "cloudflare", "mistral"):
            with reply(chat('{"p": "%s"}' % name)) as http:
                self.assertEqual(cloud.llm_json(name, "x"), {"p": name})
                self.assertEqual(cloud.llm_text(name, "x"), '{"p": "%s"}' % name)
                self.assertIn("chat/completions", http.call_args[0][0])
        with reply(gemini("{}")):
            self.assertEqual(cloud.llm_json("gemini", "x"), {})
            self.assertEqual(cloud.llm_text("gemini", "x"), "{}")

    def test_live_checks(self):
        self.assertEqual(cloud.live_check("nope")["detail"], "unknown provider")
        self.assertFalse(cloud.live_check("groq")["ok"])
        self.keys()
        with reply({"embeddings": {"float": [[1.0]]}}):
            self.assertTrue(cloud.live_check("cohere")["ok"])
        with reply(chat("ok")):
            for name in ("openrouter", "groq", "mistral", "cloudflare"):
                self.assertTrue(cloud.live_check(name)["ok"], name)
        with reply(b"audio"):
            self.assertTrue(cloud.live_check("elevenlabs")["ok"])
        secret = os.environ["ELEVENLABS_API_KEY"]
        answers = [(200, {}, b"{}"), cloud.CloudError("HTTP 401 for " + secret)]
        with mock.patch.object(cloud, "http", side_effect=answers):
            result = cloud.live_check("elevenlabs")
        self.assertIn("speech was refused", result["detail"])
        self.assertNotIn(secret, result["detail"])
        with mock.patch.object(cloud, "http", side_effect=cloud.CloudError("HTTP 500 " + secret)):
            result = cloud.live_check("elevenlabs")
        self.assertEqual((result["ok"], result["detail"]), (False, "HTTP 500 [key]"))
        os.environ["WHISPER_OFFLINE_ONLY"] = "1"
        with mock.patch.object(cloud, "http") as http:
            self.assertIn("Offline only", cloud.live_check("groq")["detail"])
            http.assert_not_called()


class VoiceAgent(CleanEnv):
    def test_missing_ids_are_errors(self):
        for answers, message in ([{}], "no tool id"), ([{"id": "t"}] * len(agent.CLIENT_TOOLS) + [{}], "no agent id"):
            with mock.patch.object(cloud, "eleven_json", side_effect=answers):
                with self.assertRaisesRegex(cloud.CloudError, message):
                    agent.create_agent(tempfile.mkdtemp())


class EngineService(CleanEnv):
    def test_remote_answers_are_used_and_errors_fall_back(self):
        os.environ["WHISPER_ENGINE_URL"] = "http://engine.test/"
        self.assertEqual(engine.stats()["url"], "http://engine.test")

        class Answer:
            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps(self.body).encode()

        engine._down_until = 0.0
        self.addCleanup(setattr, engine, "_down_until", 0.0)
        before = engine.stats()
        with mock.patch.object(engine.urllib.request, "urlopen", return_value=Answer({"score": 1})):
            self.assertEqual(engine.interview_feedback("q", "a", "k"), {"score": 1})
        self.assertEqual(engine.stats()["remote"], before["remote"] + 1)
        with mock.patch.object(engine.urllib.request, "urlopen", return_value=Answer({"error": "bad"})):
            point = {"text": "Heat moves", "keywords": ["heat", "move"], "wrong": []}
            out = engine.judge(point, "Heat moves")
        self.assertNotIn("error", out)
        self.assertEqual(engine.stats()["local"], before["local"] + 1)


class Pieces(CleanEnv):
    def test_dashboard_counts_points_that_never_changed(self):
        doc = {"id": "d", "title": "T", "analysis": {"points": [{"text": "Heat moves", "first_change": None}]}}
        self.assertEqual(dashboard.build([doc, {}])["points"][0]["usual_step"], None)

    def test_dotenv_paths(self):
        self.assertEqual(len(dotenv.default_paths()), 1 if os.getcwd() == os.path.dirname(
            os.path.dirname(os.path.abspath(dotenv.__file__))) else 2)
        with mock.patch.object(dotenv.os, "getcwd", return_value=tempfile.mkdtemp()):
            self.assertEqual(len(dotenv.default_paths()), 2)
        with mock.patch.object(dotenv.os, "getcwd", return_value=os.path.dirname(
                os.path.dirname(os.path.abspath(dotenv.__file__)))):
            self.assertEqual(len(dotenv.default_paths()), 1)
        os.environ["WHISPER_NO_DOTENV"] = "1"
        self.assertEqual(dotenv.default_paths(), [])

    def test_evidence_when_the_wrong_phrase_is_not_in_the_transcript(self):
        result = {"points": [{"text": "Heat moves from cold to warm", "steps": [
            {"status": "distorted", "wrong_found": ["absent phrase", "makes heat"]},
            {"status": "distorted", "wrong_found": ["never said"]}]}]}
        evidence.attach(result, ["It makes heat. Then more.", "Heat moves from cold places."])
        quotes = [row["quote"] for row in result["points"][0]["evidence"]]
        self.assertEqual(quotes, ["makes heat", "Heat moves from cold places."])

    def test_lecture_skips_sentences_with_no_content(self):
        chosen = lecture.pick_sentences("It is as it is and so it is. Heat moves from cold to warm places. "
                                        "The compressor does the main work.", 3)
        self.assertEqual(len(chosen), 2)

    def test_damaged_saved_document_does_not_block_delete(self):
        store = Store(tempfile.mkdtemp())
        self.addCleanup(store.db.close)
        doc = store.create({"title": "t"})
        store.db.execute("insert into docs values('x','broken',0,'{not json')")
        store.delete_session(doc["id"])
        self.assertIsNone(store.get(doc["id"]))

    def test_importing_the_entry_module_does_not_start_it(self):
        with mock.patch.object(server, "main") as main:
            sys.modules.pop("whisperchain.__main__", None)
            __import__("whisperchain.__main__")
        main.assert_not_called()

    def test_module_entry_point(self):
        with mock.patch.object(server, "main", return_value=7) as main, mock.patch.object(sys, "argv", ["w", "x"]):
            with self.assertRaises(SystemExit) as stop:
                runpy.run_module("whisperchain", run_name="__main__")
        self.assertEqual(stop.exception.code, 7)
        main.assert_called_once_with(["x"])


class FakePg(types.ModuleType):
    class Error(Exception):
        pass

    class OperationalError(Error):
        pass

    class InterfaceError(Error):
        pass

    def __init__(self):
        super().__init__("psycopg")
        self.rows = {}
        self.queries = []
        self.fail = {}
        self.opened = []

    def connect(self, url, **kwargs):
        if self.fail.get("connect"):
            raise self.fail["connect"]
        db = FakeConnection(self)
        self.opened.append(db)
        return db


class FakeConnection:
    def __init__(self, module):
        self.module = module
        self.closed = False

    def execute(self, query, params=None):
        self.module.queries.append((query, params))
        for fragment, error in list(self.module.fail.items()):
            if fragment != "connect" and fragment in query:
                raise error
        if self.closed:
            raise self.module.OperationalError("closed")
        found = next((rows for fragment, rows in self.module.rows.items() if fragment in query), [])
        return types.SimpleNamespace(fetchone=lambda: found[0] if found else None, fetchall=lambda: found)

    def transaction(self):
        return mock.MagicMock()

    def close(self):
        self.closed = True


class PostgresStoreWithoutAServer(unittest.TestCase):
    def setUp(self):
        self.pg = FakePg()
        kinds = types.ModuleType("psycopg.types")
        jsonb = types.ModuleType("psycopg.types.json")
        jsonb.Jsonb = lambda value: value
        patch = mock.patch.dict(sys.modules, {"psycopg": self.pg, "psycopg.types": kinds, "psycopg.types.json": jsonb})
        patch.start()
        self.addCleanup(patch.stop)
        sys.modules.pop("whisperchain.store_pg", None)
        import whisperchain.store_pg as store_pg
        self.mod = store_pg
        self.dir = tempfile.mkdtemp()

    def sql(self, fragment):
        return [p for q, p in self.pg.queries if fragment in q]

    def test_the_sqlite_fallback_adds_a_chain_it_has_not_seen(self):
        store = self.mod.FallbackStore(self.dir)
        store.save({"id": "abc", "title": "kept"})
        store.save({"id": "abc", "title": "changed"})
        self.assertEqual(store.get("abc")["title"], "changed")
        store.db.close()

    def test_tables_and_hypertables(self):
        self.assertEqual(self.mod.PgStore(self.dir, "u").info(), {"backend": "tiger", "hypertables": False})
        self.assertEqual(len(self.sql("create table")), 4)
        self.pg.rows["pg_extension"] = [(1,)]
        self.assertTrue(self.mod.PgStore(self.dir, "u").hypertables)
        self.assertEqual(len(self.sql("create_hypertable")), 2)
        self.pg.fail["create_hypertable"] = self.pg.Error("no")
        self.assertFalse(self.mod.PgStore(self.dir, "u").hypertables)

    def test_reads_and_writes(self):
        store = self.mod.PgStore(self.dir, "u")
        doc = store.create({"title": "t"})
        self.assertEqual(self.sql("insert into wc_sessions")[0][0], doc["id"])
        doc["steps"] = [{"transcript": "one", "source": "mic"}, "skip", {"transcript": 5}]
        store.save(doc)
        self.assertEqual([p[2] for p in self.sql("insert into wc_steps")], ["one", ""])
        store.save({"id": "plain"})
        self.assertIsNone(store.get("x"))
        self.assertIsNone(store.doc_get("room", "x"))
        self.pg.rows.update({"from wc_sessions": [({"id": "a"},)], "from wc_docs": [({"code": "C"},)],
                             "from wc_egress": [(1, "gemini", "analyse", 9)]})
        self.assertEqual(store.get("a"), {"id": "a"})
        self.assertEqual(store.list(), [{"id": "a"}])
        self.assertEqual(store.doc_get("room", "C"), {"code": "C"})
        self.assertEqual(store.doc_list("room"), [{"code": "C"}])
        self.assertEqual(store.room_for_session("a"), {"code": "C"})
        self.pg.rows["from wc_docs"] = []
        self.assertIsNone(store.room_for_session("b"))
        self.pg.rows["from wc_docs"] = [({"code": "C"},)]
        self.assertEqual(store.egress("a"), [{"ts": 1.0, "service": "gemini", "purpose": "analyse", "bytes": 9}])
        store.log_egress("a", "groq", "p", 1)
        store.doc_put("room", "C", {})
        store.save_audio("a", 0, b"x")
        store.delete_session("a")
        self.assertIsNone(store.load_audio("a", 0))
        self.assertEqual(len(self.sql("delete from wc_")), 5)

    def test_reconnect_then_fall_back_to_sqlite(self):
        messages = []
        store = self.mod.open_store(self.dir, "u", messages.append)
        self.assertEqual(messages, ["storage: Tiger Cloud Postgres"])
        self.assertEqual(store.url, "u")
        first = store.impl.db
        first.closed = True
        self.assertEqual(store.list(), [])
        self.assertIsNot(store.impl.db, first)
        store.impl.db.close = mock.Mock(side_effect=RuntimeError("already gone"))
        store.impl.connect()
        store.impl.db.closed = True
        self.pg.fail["connect"] = self.pg.OperationalError("down")
        self.assertEqual(store.list(), [])
        self.assertIsInstance(store.impl, Store)
        self.assertIn("switching to SQLite", messages[-1])
        store.impl.db.close()

    def test_second_failure_after_reconnecting_switches_to_sqlite(self):
        messages = []
        store = self.mod.open_store(self.dir, "u", messages.append)
        self.pg.fail["from wc_sessions"] = self.pg.OperationalError("down")
        self.assertEqual(store.list(), [])
        self.assertIsInstance(store.impl, Store)
        store.impl.db.close()

    def test_other_stores_pass_errors_through(self):
        class Broken:
            def list(self):
                raise FakeError("x")

        FakeError = self.pg.InterfaceError
        with self.assertRaisesRegex(FakeError, "x"):
            self.mod.ResilientStore(Broken(), self.dir).list()
        self.mod.ResilientStore(Broken(), self.dir).log("quiet")

    def test_opening_falls_back_to_sqlite(self):
        messages = []
        with mock.patch.dict(os.environ, {"TIGER_DATABASE_URL": ""}):
            plain = self.mod.open_store(self.dir)
        self.assertIsInstance(plain, Store)
        plain.db.close()
        self.pg.fail["connect"] = self.pg.OperationalError("down")
        for log in (messages.append, None):
            store = self.mod.open_store(self.dir, "u", log)
            self.assertIsInstance(store, Store)
            store.db.close()
        self.assertIn("OperationalError", messages[0])
        self.assertIsInstance(store, self.mod.FallbackStore)
        self.pg.fail.clear()
        self.assertEqual(self.mod.open_store(self.dir, "u").info()["backend"], "tiger")

    def test_restoring_keeps_the_original_times(self):
        store = self.mod.PgStore(self.dir, "u")
        store.restore_session({"id": "a", "title": "t"}, 12.5)
        store.restore_egress("a", 13.5, "gemini", "analyse", 9)
        self.assertEqual(self.sql("on conflict(id) do nothing")[0][:2], ("a", 12.5))
        self.assertEqual(self.sql("to_timestamp")[0], ("a", 13.5, "gemini", "analyse", 9))
        self.assertEqual(len(self.sql("update wc_sessions")), 1)

    def test_chains_that_tiger_holds_cannot_be_deleted_while_it_is_away(self):
        away = self.mod.FallbackStore(self.dir)
        local = away.create({"title": "made here"})["id"]
        away.save({"id": "remote", "title": "read from Tiger"})
        away.save({"id": "remote", "title": "changed"})
        self.assertEqual(away.get("remote")["title"], "changed")
        for sid in ("remote", "never-seen"):
            with self.assertRaisesRegex(self.mod.StorageUnavailable, "not deleted"):
                away.delete_session(sid)
        self.assertIsNotNone(away.get("remote"))
        away.delete_session(local)
        self.assertIsNone(away.get(local))

    def test_changes_are_copied_back_once(self):
        away = self.mod.FallbackStore(self.dir)
        kept = away.create({"title": "kept"})
        gone = away.create({"title": "gone"})
        away.log_egress(kept["id"], "gemini", "analyse", 5)
        away.log_egress(gone["id"], "gemini", "analyse", 6)
        away.delete_session(gone["id"])
        fresh = {"events": [], "xp": 0, "badges": [], "scores": {}, "streak": 0, "best_streak": 0, "last_day": None,
                 "opt_in": False}
        away.doc_put("profile", "new", dict(fresh, name="New"))
        away.doc_put("profile", "old", dict(fresh, name="Old", badges=["b"]))
        away.doc_put("room", "R", {"code": "R"})
        away.doc_put("room", "G", {"code": "G", "session": "x"})
        lost = away.create({"title": "lost"})["id"]
        with away.lock:
            away.db.execute("delete from sessions where id=?", (lost,))
            away.db.execute("delete from docs where id='G'")
            away.db.commit()
        target = mock.Mock()
        target.doc_get.side_effect = lambda kind, key: dict(fresh, name="Old", badges=["a"]) if key == "old" else None
        self.assertEqual(away.copy_back(target), 5)
        self.assertEqual(target.restore_session.call_args.args[0]["title"], "kept")
        self.assertEqual(target.restore_session.call_count, 1)
        sid, _, service, purpose, size = target.restore_egress.call_args.args
        self.assertEqual((sid, service, purpose, size, target.restore_egress.call_count),
                         (kept["id"], "gemini", "analyse", 5, 1))
        put = {call.args[1]: call.args[2] for call in target.doc_put.call_args_list}
        self.assertEqual(sorted(put), ["R", "new", "old"])
        self.assertEqual(put["old"]["badges"], ["a", "b"])
        self.assertIsNone(away.get(kept["id"]))
        self.assertEqual(away.copy_back(target), 0)

    def test_a_copy_that_fails_is_tried_again(self):
        away = self.mod.FallbackStore(self.dir)
        away.create({"title": "waiting"})
        target, messages = mock.Mock(), []
        target.restore_session.side_effect = self.pg.OperationalError("down")
        self.mod.copy_back(self.dir, target, messages.append)
        self.assertIn("could not copy", messages[-1])
        self.mod.copy_back(self.dir, target)
        target.restore_session.side_effect = None
        self.mod.copy_back(self.dir, target, messages.append)
        self.assertIn("copied 1 record(s)", messages[-1])
        count = len(messages)
        self.mod.copy_back(self.dir, target, messages.append)
        self.mod.copy_back(self.dir, target)
        self.assertEqual(len(messages), count)


if __name__ == "__main__":
    unittest.main()
