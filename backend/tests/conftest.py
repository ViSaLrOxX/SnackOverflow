import json
import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-pytest-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmp}/test.db"
os.environ["STORAGE_DIR"] = f"{tmp}/storage"
for name in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "MISTRAL_API_KEY",
             "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "COHERE_API_KEY",
             "ELEVENLABS_API_KEY", "ELEVENLABS_AGENT_ID", "ELEVENLABS_SOCRATIC_AGENT_ID",
             "ELEVENLABS_FACILITATOR_AGENT_ID", "YOUTUBE_API_KEY", "AUTH0_DOMAIN", "AUTH0_AUDIENCE",
             "AUTH0_CLIENT_ID", "AUTH0_CLIENT_SECRET", "AUTH0_ALLOWED_EMAILS", "WHISPER_OFFLINE_ONLY",
             "OFFLINE_ONLY", "REQUIRE_CLOUD_CONSENT", "TIGER_DATABASE_URL", "STRIPE_SECRET_KEY",
             "STRIPE_PRICE_ID", "STRIPE_WEBHOOK_SECRET", "INSIGHTS_MIN_STUDENTS"):
    os.environ[name] = ""

import httpx
import pytest
from fastapi.testclient import TestClient

from app import datalog
from app.config import settings
from app.db import SessionLocal
from app.main import app


def ok(response):
    assert response.status_code < 300, f"{response.request.method} {response.request.url} -> {response.status_code}: {response.text}"
    return response.json()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def run(client):
    def call(fn, *args, **kwargs):
        async def wrapper():
            return await fn(*args, **kwargs)
        return client.portal.call(wrapper)
    return call


@pytest.fixture
def db(run):
    def call(fn):
        async def wrapper():
            async with SessionLocal() as session:
                result = await fn(session)
                await session.commit()
                return result
        return run(wrapper)
    return call


@pytest.fixture
def make_user(client):
    def make(name="Sam", role="student"):
        return ok(client.post("/api/users", json={"name": name, "role": role}))["id"]
    return make


@pytest.fixture
def setting():
    saved = {}

    def change(**values):
        for key, value in values.items():
            saved.setdefault(key, getattr(settings, key))
            object.__setattr__(settings, key, value)

    yield change
    for key, value in saved.items():
        object.__setattr__(settings, key, value)


@pytest.fixture
def consent():
    names = []

    def give(scope, providers):
        names.append(scope)
        datalog.set_consent(scope, providers)

    yield give
    for name in names:
        datalog.set_consent(name, None)


class Web:
    def __init__(self):
        self.routes = []
        self.calls = []

    def on(self, fragment, status=200, body=None, content=None, error=None, times=None):
        self.routes.insert(0, {"fragment": fragment, "status": status, "body": body, "content": content,
                               "error": error, "times": times})

    def handle(self, request):
        self.calls.append(request)
        for route in self.routes:
            if route["fragment"] in str(request.url) and route["times"] != 0:
                if route["times"] is not None:
                    route["times"] -= 1
                if route["error"]:
                    raise route["error"]
                if route["content"] is not None:
                    return httpx.Response(route["status"], content=route["content"])
                return httpx.Response(route["status"], json=route["body"])
        raise AssertionError(f"unexpected request to {request.url}")

    def sent(self, index=-1):
        return json.loads(self.calls[index].content)


@pytest.fixture
def web(monkeypatch):
    fake = Web()
    real = httpx.AsyncClient.__init__

    def init(self, *args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(fake.handle)
        real(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", init)
    return fake

