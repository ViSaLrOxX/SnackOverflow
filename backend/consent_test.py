import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

calls = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        calls.append((self.path, self.headers.get("Authorization"), body))
        if self.path.endswith("/embed"):
            vectors = [[1.0, 0.0] if i % 2 == 0 else [1.0, 0.1] for i in range(len(body["texts"]))]
            payload = {"embeddings": {"float": vectors}}
        else:
            payload = {"choices": [{"message": {"content": "{\"key_points\": [\"x\"]}"}}]}
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


server = HTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % server.server_address[1]
tmp = tempfile.mkdtemp(prefix="whisper-consent-")
os.environ.update({
    "DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/c.db", "STORAGE_DIR": f"{tmp}/storage",
    "GEMINI_API_KEY": "", "OPENAI_API_KEY": "", "ANTHROPIC_API_KEY": "", "OPENROUTER_API_KEY": "or-test",
    "ELEVENLABS_API_KEY": "", "GROQ_API_KEY": "g-test", "GROQ_BASE_URL": base + "/groq",
    "MISTRAL_API_KEY": "m-test", "MISTRAL_BASE_URL": base + "/mistral",
    "OPENROUTER_BASE_URL": base + "/or", "CLOUDFLARE_API_TOKEN": "c-test", "CLOUDFLARE_ACCOUNT_ID": "acct1", "CLOUDFLARE_BASE_URL": base + "/cf",
    "COHERE_API_KEY": "co-test", "COHERE_BASE_URL": base + "/cohere",
})

import asyncio
import unittest

from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.ai import llm
from app.config import reachable, settings, split_ssl
from app.main import app
from app import datalog
from app.ai.llm import embed


class Points(BaseModel):
    key_points: list[str]


def flip(**values):
    for k, v in values.items():
        object.__setattr__(settings, k, v)


class Consent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = TestClient(app)
        cls.c = cls.ctx.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)

    def setUp(self):
        calls.clear()
        flip(offline_only=False, require_cloud_consent=False)

    def run_llm(self, provider, scope=None):
        async def go():
            with datalog.scope(scope or "general"):
                return await llm.structured(provider, "sys", "prompt", Points)
        return asyncio.run(go())

    def test_each_provider_hits_its_own_endpoint(self):
        self.assertEqual(set(llm.available_providers()), {"groq", "mistral", "cloudflare", "openrouter"})
        for name, fragment, key in (("groq", "/groq/v1/chat/completions", "g-test"),
                                    ("mistral", "/mistral/v1/chat/completions", "m-test"),
                                    ("openrouter", "/or/v1/chat/completions", "or-test"),
                                    ("cloudflare", "/cf/accounts/acct1/ai/v1/chat/completions", "c-test")):
            calls.clear()
            flip(analysis_provider=name)
            result, used = self.run_llm("analysis")
            self.assertEqual(used, name)
            self.assertEqual(result.key_points, ["x"])
            self.assertEqual(calls[0][0], fragment)
            self.assertEqual(calls[0][1], "Bearer " + key)

    def test_offline_only_blocks_everything(self):
        flip(offline_only=True)
        self.assertEqual(llm.available_providers(), [])
        result, used = self.run_llm("analysis")
        self.assertIsNone(result)
        self.assertEqual(calls, [])

    def test_consent_required_then_logged(self):
        flip(require_cloud_consent=True, analysis_provider="groq")
        user = self.c.post("/api/users", json={"name": "Owner", "role": "educator"}).json()["id"]
        made = self.c.post("/api/sessions", json={"owner_id": user, "topic": "Heat", "max_turns": 3,
                                                  "visibility": "private"}).json()
        code = made["code"]
        session_id = self.c.get(f"/api/sessions/{code}", params={"user_id": user}).json()["id"]
        result, _ = self.run_llm("analysis", scope=session_id)
        self.assertIsNone(result)
        self.assertEqual(calls, [])
        self.assertEqual(self.c.put(f"/api/sessions/{code}/consent", json={"user_id": user, "names": [], "providers": ["groq"]}).status_code, 422)
        self.assertEqual(self.c.put(f"/api/sessions/{code}/consent", json={"user_id": user, "names": ["Owner"], "providers": ["nope"]}).status_code, 400)
        ok = self.c.put(f"/api/sessions/{code}/consent", json={"user_id": user, "names": ["Owner"], "providers": ["groq"]})
        self.assertEqual(ok.status_code, 200)
        other = self.c.post("/api/users", json={"name": "Other", "role": "student"}).json()["id"]
        self.assertEqual(self.c.put(f"/api/sessions/{code}/consent", json={"user_id": other, "names": ["Other"], "providers": ["groq"]}).status_code, 403)
        result, used = self.run_llm("analysis", scope=session_id)
        self.assertEqual(used, "groq")
        log = self.c.get(f"/api/sessions/{code}/data-log", params={"user_id": user}).json()
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]["service"], "groq")
        self.assertGreater(log[0]["bytes"], 0)
        self.assertNotIn("sys", json.dumps(log))
        self.c.delete(f"/api/sessions/{code}/consent", params={"user_id": user})
        calls.clear()
        result, _ = self.run_llm("analysis", scope=session_id)
        self.assertIsNone(result)
        self.assertEqual(calls, [])

    def test_user_consent_scope(self):
        user = self.c.post("/api/users", json={"name": "Solo", "role": "student"}).json()["id"]
        self.assertFalse(self.c.get("/api/consent", params={"user_id": user}).json()["given"])
        self.c.put("/api/consent", json={"user_id": user, "names": ["Solo"], "providers": ["cohere", "groq"]})
        self.assertEqual(self.c.get("/api/consent", params={"user_id": user}).json()["providers"], ["cohere", "groq"])
        self.assertEqual(self.c.get("/api/egress", params={"user_id": user}).json()["entries"], [])
        self.c.delete("/api/consent", params={"user_id": user})
        self.assertFalse(self.c.get("/api/consent", params={"user_id": user}).json()["given"])

    def test_cohere_paraphrase_upgrade(self):
        async def go():
            with datalog.scope("s1"):
                return await embed(["alpha beta gamma", "one two three", "four five six"])
        vectors = asyncio.run(go())
        self.assertEqual(len(vectors), 3)
        self.assertEqual(calls[0][0], "/cohere/v2/embed")
        self.assertEqual(calls[0][1], "Bearer co-test")
        flip(offline_only=True)
        self.assertIsNone(asyncio.run(go()))

    def test_health_reports_policy(self):
        flip(require_cloud_consent=True)
        health = self.c.get("/api/health").json()
        self.assertTrue(health["cloud_consent_required"])
        self.assertFalse(health["offline_only"])


class Database(unittest.TestCase):
    def test_split_ssl(self):
        url, args = split_ssl("postgresql+asyncpg://u:p@host:5432/db?sslmode=require&channel_binding=require")
        self.assertEqual(url, "postgresql+asyncpg://u:p@host:5432/db")
        self.assertEqual(args, {"ssl": True})
        self.assertEqual(split_ssl("postgresql+asyncpg://u:p@host/db?sslmode=disable")[1], {})
        self.assertEqual(split_ssl("sqlite+aiosqlite:///x.db"), ("sqlite+aiosqlite:///x.db", {}))

    def test_empty_env_values_use_defaults(self):
        import subprocess
        import sys

        code = "from app.config import settings; print(settings.database_url, settings.gemini_model, settings.cohere_threshold)"
        env = {**os.environ, "DATABASE_URL": "", "GEMINI_MODEL": "", "COHERE_THRESHOLD": "", "STORAGE_DIR": ""}
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env,
                             cwd=os.path.dirname(os.path.abspath(__file__)))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(out.stdout.startswith("sqlite+aiosqlite:///"))
        self.assertIn("gemini-3.1-flash-lite 0.8", out.stdout)

    def test_unreachable_host_detected(self):
        self.assertFalse(reachable("postgresql+asyncpg://u:p@127.0.0.1:9/db", timeout=1))
        self.assertTrue(reachable("sqlite+aiosqlite:///x.db"))
        self.assertTrue(reachable("postgresql+asyncpg://u:p@127.0.0.1:%d/db" % server.server_address[1]))


if __name__ == "__main__":
    unittest.main()
