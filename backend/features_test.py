import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-features-")
os.environ.update({"DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/features.db", "STORAGE_DIR": f"{tmp}/storage",
                   "REQUIRE_CLOUD_CONSENT": "1", "WHISPER_OFFLINE_ONLY": "", "AUTH0_DOMAIN": "", "TIGER_DATABASE_URL": ""})
for key in ("ANTHROPIC_API_KEY", "YOUTUBE_API_KEY", "GROQ_API_KEY", "MISTRAL_API_KEY", "OPENROUTER_API_KEY",
            "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY", "ELEVENLABS_AGENT_ID", "ELEVENLABS_FACILITATOR_AGENT_ID"):
    os.environ[key] = ""
os.environ.update({"GEMINI_API_KEY": "fake-gemini", "OPENAI_API_KEY": "fake-openai",
                   "ELEVENLABS_API_KEY": "fake-eleven"})

import asyncio

import httpx
from fastapi.testclient import TestClient

from app import facilitator
from app.ai import llm
from app.main import app

model_calls, web_calls = [], []


def fake_model(name):
    async def call(*_):
        model_calls.append(name)
        raise RuntimeError("no real model in tests")
    return call


for provider in list(llm._CALLS):
    llm._CALLS[provider] = fake_model(provider)


def answer(request):
    web_calls.append((request.method, request.url.host, request.url.path))
    path = request.url.path
    if path == "/v1/convai/tools":
        return httpx.Response(200, json={"id": f"tool{len(web_calls)}"})
    if path == "/v1/convai/agents/create":
        return httpx.Response(200, json={"agent_id": "agent_test"})
    if path.endswith("/get-signed-url"):
        return httpx.Response(200, json={"signed_url": "wss://example.test/signed"})
    return httpx.Response(500)


real_init = httpx.AsyncClient.__init__


def fake_init(self, *args, **kwargs):
    kwargs["transport"] = httpx.MockTransport(answer)
    real_init(self, *args, **kwargs)


httpx.AsyncClient.__init__ = fake_init


def expect(r, code=200):
    assert r.status_code == code, f"{r.request.method} {r.request.url.path}: {r.status_code} != {code}: {r.text}"
    return r.json()


AGENT = {"X-Whisper-Client": "agent"}
REFERENCE = "A heat pump transfers heat from a colder region to a warmer region using external work."
POINTS = ["A heat pump transfers heat | wrong: creates heat", "Heat goes from a colder region to a warmer region",
          "It uses external work"]

with TestClient(app) as c:
    health = expect(c.get("/api/health"))
    assert health["cloud_consent_required"] and not health["facilitator"], health
    guide, ben, cal = (expect(c.post("/api/users", json={"name": n}))["id"] for n in ("Guide", "Ben", "Cal"))

    room = expect(c.post("/api/sessions", json={"owner_id": guide, "topic": "Heat pumps", "mode": "seats",
                                                "max_turns": 4}))
    seats, base = room["code"], f"/api/sessions/{room['code']}"
    assert room["seats"] == [None] * 4
    expect(c.post(f"{base}/seats", json={"user_id": ben, "name": "Ben"}))
    expect(c.post(f"{base}/reference", data={"user_id": guide, "text": REFERENCE}))
    expect(c.put(f"{base}/key-points", json={"user_id": guide, "key_points": POINTS}))
    assert expect(c.post(f"{base}/seats", json={"user_id": ben, "name": "ben"}))["seat"] == 0
    expect(c.post(f"{base}/seats", json={"user_id": cal, "name": "BEN"}), 409)
    expect(c.post(f"{base}/turns", data={"turn_index": 0, "user_id": cal, "text": "I am not Ben."}), 403)
    expect(c.post(f"{base}/ai-turns", json={"user_id": guide, "style": "omit"}), 409)
    expect(c.post(f"{base}/fill-ai", json={"user_id": ben}), 403)
    expect(c.post(f"{base}/fill-ai", json={"user_id": guide}), 409)
    turn = expect(c.post(f"{base}/turns", data={"turn_index": 0, "user_id": ben, "text": "It moves heat from cold to warm with work."}))
    assert turn["speaker"] == "Ben" and turn["user_id"] == ben
    expect(c.post(f"{base}/turns", data={"turn_index": 1, "user_id": guide, "text": "Nobody sits here."}), 409)
    expect(c.delete(f"{base}/seats/0", params={"user_id": ben}), 404)
    assert expect(c.post(f"{base}/seats", json={"user_id": guide, "name": "Dana"}))["seat"] == 1
    turn = expect(c.post(f"{base}/turns", data={"turn_index": 1, "user_id": guide, "text": "It moves heat using work."}))
    assert turn["speaker"] == "Dana" and turn["user_id"] is None, turn
    assert expect(c.post(f"{base}/seats", json={"user_id": cal, "name": "Cal"}))["seat"] == 2
    expect(c.delete(f"{base}/seats/2", params={"user_id": ben}), 403)
    expect(c.delete(f"{base}/seats/2", params={"user_id": cal}))
    filled = expect(c.post(f"{base}/fill-ai", json={"user_id": guide}))
    assert filled["filled"] == 2 and filled["session"]["status"] == "repair", filled
    turns = filled["session"]["turns"]
    assert [t["is_ai"] for t in turns] == [False, False, True, True]
    assert [t["ai_style"] for t in turns[2:]] == ["jargon", "wrong_assumption"]
    assert "creates heat" in turns[3]["transcript"] and "creates heat" in turns[3]["planted_change"], turns[3]
    assert not model_calls
    print("seats: names, passing one laptop round and AI filling the gaps")

    mid = expect(c.post("/api/sessions", json={"owner_id": guide, "topic": "t", "mode": "seats", "max_turns": 3}))
    base_mid = f"/api/sessions/{mid['code']}"
    expect(c.post(f"{base_mid}/reference", data={"user_id": guide, "text": REFERENCE}))
    expect(c.put(f"{base_mid}/key-points", json={"user_id": guide, "key_points": POINTS}))
    expect(c.post(f"{base_mid}/seats", json={"user_id": ben, "name": "Ben"}))
    expect(c.post(f"{base_mid}/turns", data={"turn_index": 0, "user_id": ben, "text": "It moves heat."}))
    expect(c.get(f"{base_mid}/brief", params={"user_id": ben}), 403)
    expect(c.post(f"{base_mid}/facilitator", json={"user_id": ben}), 403)

    expect(c.post(f"{base}/facilitator", json={"user_id": ben}), 503)
    web_calls.clear()
    assert asyncio.run(facilitator.create_agent()) == "agent_test"
    assert len(web_calls) == len(facilitator.CLIENT_TOOLS) + 1, web_calls
    assert expect(c.get("/api/health"))["facilitator"]
    web_calls.clear()
    expect(c.post(f"{base}/facilitator", json={"user_id": ben}), 403)
    assert not web_calls
    expect(c.put(f"{base}/consent", json={"user_id": guide, "names": ["Ben", "Dana"], "providers": ["elevenlabs"]}))
    expect(c.post(f"{base}/facilitator", json={"user_id": "stranger"}), 403)
    started = expect(c.post(f"{base}/facilitator", json={"user_id": ben}))
    assert started["signed_url"] == "wss://example.test/signed" and "Step 4" in started["brief"]
    assert [p["point_id"] for p in started["points"]] == ["p1", "p2", "p3"]
    assert web_calls == [("GET", "api.elevenlabs.io", "/v1/convai/conversation/get-signed-url")], web_calls
    off = expect(c.post("/api/sessions", json={"owner_id": guide, "topic": "t", "offline": True}))["code"]
    expect(c.post(f"/api/sessions/{off}/facilitator", json={"user_id": guide}), 409)
    print("facilitator: set up once, gated by membership, consent and offline rooms")

    iv = expect(c.post("/api/interviews", json={"user_id": cal, "mode": "viva", "topic": "t", "pressure": True}))
    assert iv["pressure"]
    assert not expect(c.patch(f"/api/interviews/{iv['id']}", json={"user_id": cal, "pressure": False}))["pressure"]
    expect(c.patch(f"/api/interviews/{iv['id']}", json={"user_id": ben, "pressure": True}), 404)
    print("interview: pressure mode can be switched off, only by its owner")

print("OK")
