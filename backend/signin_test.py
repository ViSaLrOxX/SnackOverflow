import os
import tempfile
import time
from urllib.parse import parse_qs, urlsplit

tmp = tempfile.mkdtemp(prefix="whisper-signin-")
os.environ.update({
    "DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/signin.db", "STORAGE_DIR": f"{tmp}/storage",
    "AUTH0_DOMAIN": "whisper-test.eu.auth0.com", "AUTH0_AUDIENCE": "https://api.whisperchain.test",
    "AUTH0_CLIENT_ID": "client123", "AUTH0_CLIENT_SECRET": "not-a-real-secret",
    "AUTH0_ALLOWED_EMAILS": "Ada@Example.test, bo@example.test", "WHISPER_SESSION_SECRET": "test-" * 10,
    "WHISPER_BASE_URL": "http://localhost:5173", "WHISPER_OFFLINE_ONLY": "1", "TIGER_DATABASE_URL": "",
})

import httpx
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


def token(sub, audience, **extra):
    now = int(time.time())
    return jwt.encode({"sub": sub, "aud": audience, "iss": "https://whisper-test.eu.auth0.com/", "iat": now,
                       "exp": now + 600, **extra}, private_key, algorithm="RS256")


people = {
    "ada": {"sub": "auth0|ada", "name": "Ada", "email": "ada@example.test", "email_verified": True},
    "eve": {"sub": "auth0|eve", "name": "Eve", "email": "eve@example.test", "email_verified": True},
    "bo": {"sub": "auth0|bo", "name": "Bo", "email": "bo@example.test", "email_verified": False},
}
signing_in = {"who": "ada", "nonce": ""}


def answer(request):
    if request.url.path == "/oauth/token":
        who = people[signing_in["who"]]
        claims = {k: v for k, v in who.items() if k != "sub"}
        return httpx.Response(200, json={
            "id_token": token(who["sub"], "client123", nonce=signing_in["nonce"], **claims),
            "access_token": token(who["sub"], "https://api.whisperchain.test")})
    if request.url.path == "/userinfo":
        sub = jwt.decode(request.headers["authorization"][7:], options={"verify_signature": False})["sub"]
        return httpx.Response(200, json=people[sub.split("|")[1]])
    return httpx.Response(500)


real_init = httpx.AsyncClient.__init__


def fake_init(self, *args, **kwargs):
    kwargs["transport"] = httpx.MockTransport(answer)
    real_init(self, *args, **kwargs)


httpx.AsyncClient.__init__ = fake_init


def expect(r, code=200):
    assert r.status_code == code, f"{r.request.method} {r.request.url.path}: {r.status_code} != {code}: {r.text}"
    return r


def sign_in(c, who, **override):
    start = expect(c.get("/auth/login", follow_redirects=False), 302)
    query = parse_qs(urlsplit(start.headers["location"]).query)
    assert query["redirect_uri"] == ["http://localhost:5173/auth/callback"]
    signing_in.update(who=who, nonce=override.get("nonce", query["nonce"][0]))
    return c.get("/auth/callback", params={"code": "abc", "state": override.get("state", query["state"][0])},
                 follow_redirects=False)


with TestClient(app, base_url="http://localhost:5173") as c:
    health = expect(c.get("/api/health")).json()
    assert health["server_sign_in"] and health["auth"] == "auth0"
    expect(c.get("/api/sessions"), 401)
    expect(c.get("/auth/me"), 401)

    expect(c.get("/auth/callback", params={"code": "abc", "state": "x"}), 401)
    expect(sign_in(c, "ada", state="forged"), 401)
    expect(sign_in(c, "ada", nonce="forged"), 401)
    expect(sign_in(c, "eve"), 403)
    expect(sign_in(c, "bo"), 403)
    expect(c.get("/auth/me"), 401)
    print("server sign-in: bad state, bad nonce, unlisted and unverified emails are refused")

    done = expect(sign_in(c, "ada"), 302)
    cookie = done.headers["set-cookie"].lower()
    assert "wc_session=" in cookie and "httponly" in cookie and "samesite=lax" in cookie, cookie
    assert expect(c.get("/auth/me")).json() == {"name": "Ada", "email": "ada@example.test"}
    ada = expect(c.post("/api/me", json={}, headers={"Origin": "http://localhost:5173"})).json()
    assert ada["name"] == "Ada"
    expect(c.post("/api/me", json={}, headers={"Origin": "https://evil.example"}), 403)
    expect(c.post("/api/me", json={}, headers={"Sec-Fetch-Site": "cross-site"}), 403)
    agent_token = expect(c.get("/auth/token")).json()["access_token"]
    print("server sign-in: cookie session works and cross-site writes are refused")

    c.cookies.clear()
    bearer = {"Authorization": f"Bearer {agent_token}"}
    assert expect(c.get("/api/me", headers=bearer)).json()["id"] == ada["id"]
    outsider = token("auth0|eve", "https://api.whisperchain.test")
    expect(c.get("/api/sessions", headers={"Authorization": f"Bearer {outsider}"}), 403)
    unverified = token("auth0|bo", "https://api.whisperchain.test")
    expect(c.get("/api/sessions", headers={"Authorization": f"Bearer {unverified}"}), 403)
    wrong = token("auth0|ada", "client123")
    expect(c.get("/api/sessions", headers={"Authorization": f"Bearer {wrong}"}), 401)
    c.cookies.set("wc_session", "tampered")
    expect(c.get("/api/sessions"), 401)
    c.cookies.clear()
    print("allowlist: applies to bearer tokens too")

    expect(sign_in(c, "ada"), 302)
    out = expect(c.get("/auth/logout", follow_redirects=False), 302)
    assert "/v2/logout" in out.headers["location"]
    expect(c.get("/auth/me"), 401)
    print("sign out clears the session")

print("OK")
