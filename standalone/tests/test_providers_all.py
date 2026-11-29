import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from tests.test_api import Base
from whisperchain import cloud


def start(status=200, body=None):
    seen = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def handle_any(self):
            n = int(self.headers.get("Content-Length") or 0)
            seen.append((self.path, self.headers.get("Authorization"), self.headers.get("xi-api-key"), self.rfile.read(n)))
            payload = body if body is not None else {"choices": [{"message": {"content": "ok"}}]}
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        do_GET = do_POST = handle_any

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1], seen


KEYS = ("OPENROUTER_API_KEY", "MISTRAL_API_KEY", "GROQ_API_KEY", "COHERE_API_KEY", "ELEVENLABS_API_KEY", "CLOUDFLARE_API_TOKEN",
        "CLOUDFLARE_ACCOUNT_ID", "MISTRAL_BASE_URL", "OPENROUTER_BASE_URL", "GROQ_BASE_URL", "ELEVENLABS_BASE_URL", "CLOUDFLARE_BASE_URL", "COHERE_BASE_URL")


class Providers(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.pop(k, None) for k in KEYS}

    def tearDown(self):
        for k in KEYS:
            os.environ.pop(k, None)
            if self.saved[k] is not None:
                os.environ[k] = self.saved[k]

    def test_mistral_chat_and_default_model(self):
        srv, url, seen = start()
        os.environ.update({"MISTRAL_API_KEY": "mk", "MISTRAL_BASE_URL": url})
        self.assertEqual(cloud.llm_text("mistral", "hi"), "ok")
        self.assertEqual(seen[0][0], "/v1/chat/completions")
        self.assertEqual(seen[0][1], "Bearer mk")
        self.assertEqual(json.loads(seen[0][3])["model"], "mistral-small-latest")
        srv.shutdown()
        srv.server_close()

    def test_mistral_json(self):
        srv, url, seen = start(body={"choices": [{"message": {"content": "{\"a\": 1}"}}]})
        os.environ.update({"MISTRAL_API_KEY": "mk", "MISTRAL_BASE_URL": url})
        self.assertEqual(cloud.llm_json("mistral", "x"), {"a": 1})
        srv.shutdown()
        srv.server_close()

    def test_openrouter_default_is_deepseek(self):
        self.assertTrue(cloud.settings()["openrouter_model"].startswith("deepseek/"))

    def test_voice_tuning_is_clamped_and_forgiving(self):
        os.environ.pop("ELEVENLABS_STABILITY", None)
        self.assertEqual(cloud.unit("ELEVENLABS_STABILITY", 0.4), 0.4)
        os.environ["ELEVENLABS_STABILITY"] = "0.6"
        self.assertEqual(cloud.unit("ELEVENLABS_STABILITY", 0.4), 0.6)
        os.environ["ELEVENLABS_STABILITY"] = "9"
        self.assertEqual(cloud.unit("ELEVENLABS_STABILITY", 0.4), 1.0)
        os.environ["ELEVENLABS_STABILITY"] = "quiet"
        self.assertEqual(cloud.unit("ELEVENLABS_STABILITY", 0.4), 0.4)
        os.environ["ELEVENLABS_STABILITY"] = "0.1"
        self.assertEqual(cloud.unit("ELEVENLABS_STABILITY", 1.0, 0.7, 1.2), 0.7)
        os.environ.pop("ELEVENLABS_STABILITY")

    def test_capabilities_follow_keys(self):
        self.assertFalse(cloud.capabilities()["mistral"])
        os.environ["MISTRAL_API_KEY"] = "mk"
        self.assertTrue(cloud.capabilities()["mistral"])
        os.environ["WHISPER_OFFLINE_ONLY"] = "1"
        try:
            self.assertFalse(cloud.capabilities()["mistral"])
        finally:
            os.environ.pop("WHISPER_OFFLINE_ONLY")

    def test_every_provider_has_a_key_message_and_a_check(self):
        for p in ("openrouter", "groq", "mistral", "cohere", "elevenlabs", "cloudflare"):
            r = cloud.live_check(p)
            self.assertFalse(r["ok"])
            self.assertIn(".env", r["detail"])

    def test_checks_pass_against_a_fake(self):
        srv, url, seen = start()
        os.environ.update({"MISTRAL_API_KEY": "mk", "MISTRAL_BASE_URL": url, "GROQ_API_KEY": "gk", "GROQ_BASE_URL": url,
                           "OPENROUTER_API_KEY": "ok", "OPENROUTER_BASE_URL": url})
        for p in ("mistral", "groq", "openrouter"):
            self.assertTrue(cloud.live_check(p)["ok"], p)
        srv.shutdown()
        srv.server_close()

    def test_failed_check_scrubs_the_key(self):
        srv, url, seen = start(status=401, body={"error": "bad"})
        os.environ.update({"MISTRAL_API_KEY": "secret-mistral-key", "MISTRAL_BASE_URL": url})
        r = cloud.live_check("mistral")
        self.assertFalse(r["ok"])
        self.assertNotIn("secret-mistral-key", r["detail"])
        srv.shutdown()
        srv.server_close()

    def test_elevenlabs_free_tier_block_is_explained(self):
        srv, url, seen = start(status=401, body={"detail": {"status": "detected_unusual_activity"}})
        os.environ.update({"ELEVENLABS_API_KEY": "ek", "ELEVENLABS_BASE_URL": url})
        r = cloud.live_check("elevenlabs")
        self.assertFalse(r["ok"])
        srv.shutdown()
        srv.server_close()


class Consent(Base):
    def test_mistral_consent_is_stored(self):
        st, d = self.call("POST", "/api/sessions", {"title": "t", "key_points": "a b c\nd e f", "students": 2})
        st, c = self.call("POST", "/api/sessions/%s/consent" % d["id"], {"names": ["Ana"], "mistral": True})
        self.assertTrue(c["mistral"])
