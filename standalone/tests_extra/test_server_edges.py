import base64
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tests.test_analysis import CHAIN, KP
from tests.test_api import Base
from whisperchain import agent, cloud, server, uploadscan
from whisperchain.store import Store


class Requests(Base):
    def compared(self):
        sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "offline"})
        return sid

    def url(self, sid, tail=""):
        return "/api/sessions/%s%s" % (sid, tail)

    def test_bodies_must_be_json_objects(self):
        status, body = self.call("POST", "/api/sessions", raw=b"[1]", ctype="application/json")
        self.assertEqual((status, body["error"]), (400, "expected an object"))

    def test_small_read_routes(self):
        self.assertIn("remote", self.call("GET", "/api/engine")[1])
        self.assertEqual(self.call("GET", "/api/demo")[0], 200)
        sid = self.make()
        self.assertEqual(self.call("GET", self.url(sid, "/report"))[1]["title"], "Heat")
        self.assertEqual(self.call("GET", self.url(sid, "/egress"))[1], {"egress": []})
        for path in (self.url(sid, "/nothing"), "/api/sessions/%s/x" % "missing", "/api/nothing"):
            self.assertEqual(self.call("GET", path)[0], 404, path)
        self.assertEqual(self.call("PUT", "/api/sessions", {})[0], 404)
        self.assertEqual(self.call("POST", self.url(sid), {})[0], 404)

    def test_session_removed_while_waiting_for_its_lock(self):
        sid = self.make()
        store = self.srv.app.store
        real = store.get(sid)
        with mock.patch.object(store, "get", side_effect=[real, None]):
            self.assertEqual(self.call("GET", self.url(sid))[0], 404)

    def test_room_audio(self):
        _, room = self.call("POST", "/api/rooms", {"host": "Rao", "title": "H", "key_points": KP, "students": 2})
        self.call("POST", "/api/rooms/%s/join" % room["code"], {"name": "Ana"})
        path = "/api/rooms/%s/seats/0/audio?name=Ana" % room["code"]
        self.assertEqual(self.call("GET", path)[0], 404)
        sid = self.srv.app.arena.room(room["code"])["session"]
        self.srv.app.store.save_audio(sid, 0, b"sound")
        self.assertEqual(self.call("GET", path), (200, b"sound"))

    def test_unexpected_errors_are_not_leaked(self):
        with mock.patch.object(self.srv.app.store, "list", side_effect=RuntimeError("secret detail")):
            status, body = self.call("GET", "/api/sessions")
        self.assertEqual((status, body), (500, {"error": "internal error"}))

    def test_input_checks(self):
        sid = self.compared()
        post = lambda tail, body: self.call("POST", self.url(sid, tail), body)[0]
        self.assertEqual(post("/steps/0/transcribe", {"provider": "other"}), 400)
        self.assertEqual(post("/narrate", {"text": " "}), 400)
        self.assertEqual(post("/challenge", {"point_id": "p1", "message": " "}), 400)
        self.assertEqual(post("/challenges/7/confirm", {}), 400)
        self.assertEqual(post("/repair", {"text": " "}), 400)

    def test_mastra_calls_are_logged_only_with_consent(self):
        os.environ["GEMINI_API_KEY"] = "k"
        sid = self.make()
        log = lambda body: self.call("POST", self.url(sid, "/egress"), body)
        self.assertEqual(log({"service": "other"})[0], 400)
        self.assertEqual(log({"service": "mastra-gemini"})[0], 403)
        self.consent(sid)
        self.assertEqual(log({"service": "mastra-gemini", "purpose": "p", "bytes": 3})[1], {"logged": True})
        self.assertEqual(self.call("GET", self.url(sid, "/report"))[1]["egress"][-1]["service"], "mastra-gemini")

    def test_challenge_confirmation_keeps_one_dispute(self):
        sid = self.compared()
        voice = {"point_id": "p1", "message": "we heard it", "source": "voice", "step": 1, "status": "survived"}
        confirm = lambda i: self.call("POST", self.url(sid, "/challenges/%d/confirm" % i), {})[1]
        for i in range(2):
            self.call("POST", self.url(sid, "/challenge"), voice)
            self.assertEqual(confirm(i)["disputes"], ["p1"])
        typed = {"point_id": "p1", "message": "typed"}
        for _ in range(2):
            self.assertEqual(self.call("POST", self.url(sid, "/challenge"), typed)[1]["disputes"], ["p1"])

    def test_a_voice_challenge_with_an_odd_status_or_step_changes_no_verdict(self):
        sid = self.compared()
        for i, (status, step) in enumerate((({"a": 1}, 1), ("survived", True))):
            self.call("POST", self.url(sid, "/challenge"),
                      {"point_id": "p1", "message": "m", "source": "voice", "step": step, "status": status})
            code, body = self.call("POST", self.url(sid, "/challenges/%d/confirm" % i), {})
            self.assertEqual((code, body["state"]), (200, "confirmed"))
        self.assertEqual(self.call("GET", self.url(sid))[1]["verdicts"], [])

    def test_resolving_something_that_was_not_disputed(self):
        sid = self.compared()
        self.assertEqual(self.call("POST", self.url(sid, "/resolve"), {"point_id": "p1"})[1]["disputes"], [])

    def test_verdict_undo_without_a_comparison(self):
        sid = self.make()
        status, body = self.call("POST", self.url(sid, "/verdict/undo"), {"point_id": "p1"})
        self.assertEqual((status, body), (200, None))

    def test_uploads_can_be_checked_without_being_remembered(self):
        data = base64.b64encode(b"Photosynthesis turns light into chemical energy inside chloroplasts.").decode()
        upload = {"filename": "n.txt", "data": data, "remember": False}
        for _ in range(2):
            status, body = self.call("POST", "/api/scan", upload)
            self.assertEqual(status, 200)
            self.assertFalse(body["flagged"])


class WithProviders(Base):
    keys = True

    def compared(self):
        sid = self.make()
        self.call("POST", "/api/sessions/%s/analyze" % sid, {"engine": "offline"})
        self.consent(sid)
        return sid

    def post(self, sid, tail, body):
        return self.call("POST", "/api/sessions/%s%s" % (sid, tail), body)

    def test_provider_failures_fall_back(self):
        sid = self.compared()
        down = cloud.CloudError("down")
        self.srv.app.store.save_audio(sid, 0, b"sound")
        with mock.patch.object(cloud, "gemini_transcribe", side_effect=down):
            self.assertEqual(self.post(sid, "/steps/0/transcribe", {})[0], 502)
        self.assertEqual(self.post(sid, "/steps/1/transcribe", {})[0], 400)
        with mock.patch.object(cloud, "eleven_tts", side_effect=down):
            self.assertEqual(self.post(sid, "/narrate", {"text": "hi"})[1]["reason"], "down")
        with mock.patch.object(cloud, "llm_text", side_effect=down):
            for tail, body in (("/challenge", {"point_id": "p1", "message": "m"}),
                               ("/ask", {"point_id": "p1", "question": "q"})):
                self.assertEqual(self.post(sid, tail, body)[1]["engine"], "offline")
        with mock.patch.object(agent, "ensure_agent", side_effect=down):
            self.assertEqual(self.post(sid, "/agent", {})[0], 503)

    def test_unconfigured_transcription(self):
        sid = self.compared()
        del os.environ["GEMINI_API_KEY"]
        self.assertEqual(self.post(sid, "/steps/0/transcribe", {})[0], 503)

    def test_a_single_provider_name_can_limit_the_choice(self):
        consent = {"given": True, "gemini": True, "groq": True}
        self.assertEqual(self.srv.app.llm_from(consent, "gemini"), "gemini")
        self.assertIsNone(self.srv.app.llm_from(consent, "groq"))
        with mock.patch.dict(os.environ, {"WHISPER_LLM": "unknown"}):
            self.assertEqual(self.srv.app.llm_from(consent), "gemini")


class Commands(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"WHISPER_NO_DOTENV": "1"})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("TIGER_DATABASE_URL", None)

    def run_command(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = server.main(list(argv))
        return code, out.getvalue()

    def test_key_check(self):
        for ok, code, word in ((True, 0, "ok: "), (False, 1, "failed: ")):
            with mock.patch.object(cloud, "live_check", return_value={"ok": ok, "detail": "d"}):
                self.assertEqual(self.run_command("check", "groq"), (code, word + "d\n"))

    def test_model_download(self):
        with mock.patch.object(uploadscan, "fetch_nsfw_model", side_effect=OSError("offline")):
            self.assertEqual(self.run_command("fetch-nsfw")[0], 1)
        for ready, code, last in ((True, 0, "Ready."), (False, 1, "no runtime")):
            with mock.patch.object(uploadscan, "fetch_nsfw_model", return_value=("dest", "abc")), \
                    mock.patch.object(uploadscan, "nsfw_available", return_value=(ready, "no runtime")):
                got, text = self.run_command("fetch-nsfw")
            self.assertEqual(got, code)
            self.assertIn(last, text)

    def database_module(self, store=None, **kwargs):
        module = mock.Mock()
        module.PgStore = mock.Mock(return_value=store, **kwargs)
        module.open_store = mock.Mock(return_value="database store")
        return mock.patch.dict(sys.modules, {"whisperchain.store_pg": module}), module

    def test_storage_check(self):
        self.assertEqual(self.run_command("check-storage"), (1, "failed: TIGER_DATABASE_URL is not set\n"))
        os.environ["TIGER_DATABASE_URL"] = "postgres://x"
        with mock.patch.dict(sys.modules, {"whisperchain.store_pg": None}):
            self.assertIn("psycopg is not installed", self.run_command("check-storage")[1])
        patch, _ = self.database_module(side_effect=RuntimeError)
        with patch:
            self.assertIn("RuntimeError", self.run_command("check-storage")[1])
        for title, hyper, code, word in (("storage check", True, 0, "hypertables on"),
                                         ("other", False, 1, "plain tables")):
            store = mock.Mock(hypertables=hyper)
            store.create.return_value = {"id": "1"}
            store.get.return_value = {"title": title}
            store.egress.return_value = [1]
            patch, _ = self.database_module(store)
            with patch:
                got, text = self.run_command("check-storage")
            self.assertEqual(got, code)
            self.assertIn(word, text)
            store.delete_session.assert_called_once_with("1")

    def test_choosing_the_store(self):
        os.environ["TIGER_DATABASE_URL"] = "postgres://x"
        folder = tempfile.mkdtemp()
        patch, module = self.database_module()
        with patch:
            self.assertEqual(server.open_store(folder), "database store")
        module.open_store.assert_called_once_with(folder, log=print)
        out = io.StringIO()
        with mock.patch.dict(sys.modules, {"whisperchain.store_pg": None}), redirect_stdout(out):
            store = server.open_store(folder)
        self.assertIsInstance(store, Store)
        store.db.close()
        self.assertIn("psycopg is not installed", out.getvalue())

    def test_serving_prints_status_and_stops_on_ctrl_c(self):
        served = mock.Mock()
        served.serve_forever.side_effect = KeyboardInterrupt
        names = ["GEMINI_API_KEY", "GROQ_API_KEY", "MISTRAL_API_KEY", "OPENROUTER_API_KEY", "COHERE_API_KEY",
                 "ELEVENLABS_API_KEY"]
        for name in names:
            os.environ.pop(name, None)
        for loaded, keys in (([".env"], False), ([], True)):
            if keys:
                os.environ.update({name: "k" for name in names})
            with mock.patch.object(server, "build_server", return_value=served), \
                    mock.patch.object(server.dotenv, "load", return_value=loaded):
                code, text = self.run_command("--port", "0")
            self.assertEqual(code, 0)
            self.assertEqual("Loaded settings from .env" in text, bool(loaded))
            self.assertEqual("GROQ_API_KEY" in text, not keys)


if __name__ == "__main__":
    unittest.main()
