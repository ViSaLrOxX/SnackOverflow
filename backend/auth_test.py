import os
import tempfile
import time

tmp = tempfile.mkdtemp(prefix="whisper-auth-")
os.environ.update({
    "DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/auth.db",
    "STORAGE_DIR": f"{tmp}/storage",
    "AUTH0_DOMAIN": "whisper-test.eu.auth0.com",
    "AUTH0_AUDIENCE": "https://api.whisperchain.test",
})
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "YOUTUBE_API_KEY",
            "GROQ_API_KEY", "MISTRAL_API_KEY", "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY"):
    os.environ[key] = ""

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app import auth
from app.main import app

private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJWKS:
    def get_signing_key_from_jwt(self, token):
        return type("Key", (), {"key": private_key.public_key()})()


auth._jwks_client.cache_clear()
auth._jwks_client = lambda: FakeJWKS()


def token(sub, audience="https://api.whisperchain.test", issuer="https://whisper-test.eu.auth0.com/", **extra):
    now = int(time.time())
    return jwt.encode({"sub": sub, "aud": audience, "iss": issuer, "iat": now, "exp": now + 600, **extra},
                      private_key, algorithm="RS256")


def h(tok):
    return {"Authorization": f"Bearer {tok}"}


def expect(r, code):
    assert r.status_code == code, f"{r.request.method} {r.request.url.path}: {r.status_code} != {code}: {r.text}"
    return r.json()


with TestClient(app) as c:
    assert expect(c.get("/api/health"), 200)["auth"] == "auth0"
    expect(c.get("/api/sessions"), 401)
    expect(c.get("/api/sessions", headers=h("not-a-jwt")), 401)
    expect(c.get("/api/sessions", headers=h(token("auth0|a", audience="https://other"))), 401)
    expect(c.get("/api/sessions", headers=h(token("auth0|a", issuer="https://evil.example/"))), 401)
    print("rejects missing, malformed, wrong-audience and wrong-issuer tokens")

    A, B = h(token("auth0|alice")), h(token("auth0|bob", name="Bob B"))
    expect(c.get("/api/me", headers=A), 404)
    expect(c.post("/api/sessions", headers=A, json={"owner_id": "x", "topic": "t"}), 403)
    alice = expect(c.post("/api/me", headers=A, json={"name": "Alice", "role": "educator"}), 200)
    bob = expect(c.post("/api/me", headers=B, json={}), 200)
    assert bob["name"] == "Bob B" and alice["role"] == "educator", (alice, bob)
    assert expect(c.post("/api/me", headers=A, json={"name": "Mallory"}), 200)["name"] == "Alice"
    assert expect(c.get("/api/me", headers=A), 200)["id"] == alice["id"]
    expect(c.post("/api/users", headers=A, json={"name": "x"}), 403)
    print("sign-up via /api/me:", alice["name"], "and", bob["name"])

    expect(c.post("/api/sessions", headers=B, json={"owner_id": alice["id"], "topic": "Heat pumps"}), 403)
    expect(c.get(f"/api/users/{alice['id']}", headers=B), 403)
    code = expect(c.post("/api/sessions", headers=A, json={"owner_id": alice["id"], "topic": "Heat pumps"}), 200)["code"]
    expect(c.post(f"/api/sessions/{code}/reference", headers=B, data={"user_id": alice["id"], "text": "x" * 20}), 403)
    expect(c.post(f"/api/sessions/{code}/reference", headers=A, data={"user_id": alice["id"],
           "text": "A heat pump transfers heat from a colder region to a warmer region using external work."}), 200)
    expect(c.put(f"/api/sessions/{code}/key-points", headers=B, json={"user_id": bob["id"], "key_points": ["x"]}), 403)
    expect(c.put(f"/api/sessions/{code}/key-points", headers=A, json={"user_id": alice["id"],
           "key_points": ["Transfers heat", "Using external work"]}), 200)
    expect(c.post(f"/api/sessions/{code}/turns", headers=A, data={"user_id": bob["id"], "turn_index": 0, "text": "hi"}), 403)
    expect(c.post(f"/api/sessions/{code}/turns", headers=B, data={"user_id": bob["id"], "turn_index": 0, "text": "It moves heat using work."}), 200)
    print("cross-user writes refused; owner and own-turn actions allowed")

    expect(c.get(f"/api/sessions/{code}", headers=B, params={"user_id": alice["id"]}), 403)
    as_alice = expect(c.get(f"/api/sessions/{code}", headers=A), 200)
    assert as_alice["is_owner"] and "transcript" in as_alice["turns"][0]
    carol = h(token("auth0|carol"))
    expect(c.post("/api/me", headers=carol, json={"name": "Carol"}), 200)
    as_carol = expect(c.get(f"/api/sessions/{code}", headers=carol), 200)
    assert not as_carol["is_owner"] and "transcript" not in as_carol["turns"][0], "hidden mid-chain"
    expect(c.get(f"/api/sessions/{code}/dna", headers=carol), 403)
    expect(c.delete(f"/api/sessions/{code}", headers=B), 403)
    print("visibility comes from the token: owner sees all, others see hidden turns")

    expect(c.get("/api/dashboard", headers=A, params={"user_id": alice["id"]}), 200)
    expect(c.get("/api/dashboard", headers=B, params={"user_id": alice["id"]}), 403)
    expect(c.get("/api/dashboard", headers=carol, params={"user_id": alice["id"]}), 403)
    expect(c.get("/api/dashboard"), 401)
    print("the class dashboard is bound to the signed-in user")

print("OK")
