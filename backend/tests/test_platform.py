import asyncio
import runpy
import sys
from datetime import datetime, timedelta, timezone

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import allowlist, auth, check, check_db, config, datalog, facilitator, socratic_agent
from app import db as database
from app.routers import users
from app.services import billing, xp
from app.wc import fetch_nsfw, uploadscan

from .conftest import ok


def test_environment_helpers():
    assert config._db_url("postgres://u:p@h/d?sslmode=require&channel_binding=require") == \
        "postgresql+asyncpg://u:p@h/d?ssl=require"
    assert config._db_url("sqlite:///x") == "sqlite:///x"
    assert config.split_ssl("sqlite:///x") == ("sqlite:///x", {})
    url = "postgresql+asyncpg://h/d?sslmode=disable&channel_binding=x&a=1"
    assert config.split_ssl(url) == ("postgresql+asyncpg://h/d?a=1", {})
    assert config.split_ssl("postgresql+asyncpg://h/d?sslmode=require") == ("postgresql+asyncpg://h/d", {"ssl": True})
    assert config._at_least("9", 3) == 9 and config._at_least("x", 3) == 3
    assert config._csv(" a, ,b ") == ["a", "b"]


def test_voice_tuning_values(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_STABILITY", raising=False)
    assert config._unit("ELEVENLABS_STABILITY", 0.4) == 0.4
    monkeypatch.setenv("ELEVENLABS_STABILITY", "0.55")
    assert config._unit("ELEVENLABS_STABILITY", 0.4) == 0.55
    monkeypatch.setenv("ELEVENLABS_STABILITY", "7")
    assert config._unit("ELEVENLABS_STABILITY", 0.4) == 1.0
    monkeypatch.setenv("ELEVENLABS_STABILITY", "loud")
    assert config._unit("ELEVENLABS_STABILITY", 0.4) == 0.4
    monkeypatch.setenv("ELEVENLABS_SPEED", "0.1")
    assert config._unit("ELEVENLABS_SPEED", 1.0, 0.7, 1.2) == 0.7


def test_reachable(monkeypatch):
    assert config.reachable("sqlite:///x")

    class Open:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(config.socket, "create_connection", lambda *a, **k: Open())
    assert config.reachable("postgresql+asyncpg://h/d")

    def refuse(*a, **k):
        raise OSError

    monkeypatch.setattr(config.socket, "create_connection", refuse)
    assert not config.reachable("postgresql+asyncpg://h/d")


def test_allowlist(run, setting, web):
    allowlist._cache.clear()
    assert run(allowlist.permitted, {}, None)
    setting(auth0_domain="t.auth0.test", auth0_allowed_emails=frozenset({"a@b.test"}))
    verified = {"sub": "s", "email": "A@b.test", "email_verified": True}
    assert run(allowlist.permitted, verified, "tok")
    assert not run(allowlist.permitted, {**verified, "email_verified": False}, None)
    web.on("userinfo", body=verified)
    assert run(allowlist.permitted, {"sub": "s"}, "tok1")
    assert run(allowlist.permitted, {"sub": "s"}, "tok1")
    assert len(web.calls) == 1
    assert not run(allowlist.permitted, {"sub": "other"}, "tok1")
    web.on("userinfo", status=500, body={})
    assert not run(allowlist.permitted, {"sub": "s"}, "tok2")
    allowlist._cache.update({str(i): (0, {}) for i in range(501)})
    web.on("userinfo", body=verified)
    assert run(allowlist.permitted, {"sub": "s"}, "tok3")
    assert len(allowlist._cache) == 1


def test_token_verification(setting, monkeypatch):
    setting(auth0_domain="t.auth0.test", auth0_audience="")
    with pytest.raises(auth.AuthError, match="browser sign-in only"):
        auth.verify_token("x")
    setting(auth0_audience="api")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    class Keys:
        def get_signing_key_from_jwt(self, token):
            return type("K", (), {"key": key.public_key()})

    auth._jwks_client.cache_clear()
    assert isinstance(auth._jwks_client(), jwt.PyJWKClient)
    auth._jwks_client.cache_clear()
    monkeypatch.setattr(auth, "_jwks_client", lambda: Keys())
    claims = {"sub": "s", "aud": "api", "iss": "https://t.auth0.test/", "iat": datetime.now(timezone.utc),
              "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}
    assert auth.verify_token(jwt.encode(claims, key, algorithm="RS256"))["sub"] == "s"
    with pytest.raises(auth.AuthError):
        auth.verify_token("not-a-token")


@pytest.fixture
def signed_in(client, setting, monkeypatch):
    setting(auth0_domain="t.auth0.test", auth0_audience="api")

    def verify(token):
        if token == "bad":
            raise auth.AuthError("expired")
        return {"sub": f"auth0|{token}", "email": f"{token}@x.test", "name": f"Name {token}"}

    monkeypatch.setattr(auth, "verify_token", verify)
    return lambda token: {"Authorization": f"Bearer {token}"}


def test_signed_in_accounts(client, signed_in, setting):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=signed_in("bad")).status_code == 401
    one = signed_in("one")
    assert client.get("/api/me", headers=one).status_code == 404
    assert client.get("/api/users/abc", headers=one).status_code == 403
    assert client.post("/api/users", json={"name": "x"}, headers=one).status_code == 403
    made = ok(client.post("/api/me", headers=one))
    assert made["name"] == "Name one" and made["signed_in_with"] == "auth0"
    assert ok(client.get("/api/me", headers=one))["id"] == made["id"]
    assert ok(client.post("/api/me", json={"role": "educator", "name": "Other"}, headers=one))["name"] == "Name one"
    assert client.get(f"/api/users/{made['id']}x", headers=one).status_code == 403
    ok(client.get(f"/api/users/{made['id']}", headers=one))
    assert client.get("/api/consent", headers=one).json()["given"] is False
    setting(auth0_allowed_emails=frozenset({"nobody@x.test"}))
    assert client.get("/api/me", headers={**one, "Authorization": "Bearer one"}).status_code == 403


def test_default_learner_name_is_replaced(client, signed_in, monkeypatch):
    monkeypatch.setattr(auth, "verify_token", lambda token: {"sub": f"auth0|{token}"})
    head = {"Authorization": "Bearer anon"}
    assert ok(client.post("/api/me", headers=head))["name"] == "Learner"
    assert ok(client.post("/api/me", json={"name": "Priya"}, headers=head))["name"] == "Priya"
    assert users._claims_name({"email": "e@x.test"}) == "e@x.test"
    assert users._clean_name(3) == 3


def test_concurrent_sign_up(client, signed_in, monkeypatch):
    head = signed_in("race")
    first = ok(client.post("/api/me", headers=head))
    real = users.user_for_claims
    answers = [None]

    async def stale(db, claims):
        return answers.pop() if answers else await real(db, claims)

    monkeypatch.setattr(users, "user_for_claims", stale)
    assert ok(client.post("/api/me", headers=head))["id"] == first["id"]

    async def never(db, claims):
        return None

    monkeypatch.setattr(users, "user_for_claims", never)
    with pytest.raises(IntegrityError):
        client.post("/api/me", headers=head)


def test_local_accounts_and_profile(client, make_user, db):
    assert client.post("/api/me").status_code == 400
    assert client.get("/api/me").status_code == 404
    uid = make_user("  Ann​ <b> ")
    profile = ok(client.get(f"/api/users/{uid}"))
    assert profile["name"] == "Ann b" and profile["xp"] == 0 and profile["streak_days"] == 0
    changed = ok(client.patch(f"/api/users/{uid}", json={"leaderboard_opt_in": True, "name": "Annie"}))
    assert changed["leaderboard_opt_in"] and changed["name"] == "Annie"
    ok(client.patch(f"/api/users/{uid}", json={}))
    assert ok(client.get(f"/api/users/{uid}/gaps")) == []
    assert client.get("/api/users/nobody").status_code == 404

    async def earn(session):
        first = await xp.award(session, uid, "mock_interview", ref_id="r1")
        again = await xp.award(session, uid, "mock_interview", ref_id="r1")
        for i in range(8):
            await xp.award(session, uid, "daily_challenge", ref_id=f"d{i}")
        return len(first), again, await xp.award(session, None, "mock_interview")

    assert db(earn) == (1, [], [])
    profile = ok(client.get(f"/api/users/{uid}"))
    assert profile["xp"] == 70 and profile["streak_days"] == 1
    assert {b["id"] for b in profile["badges"]} == {"interviewee", "daily"}
    assert len(profile["recent_xp"]) == 2


def test_seven_day_streak_bonus(make_user, db):
    uid = make_user("Streak")

    async def week(session):
        today = database.now()
        for days in range(1, 7):
            session.add(database.XPEvent(user_id=uid, kind="mock_interview", points=1,
                                         created_at=(today - timedelta(days=days)).replace(tzinfo=None)))
        await session.flush()
        before = await xp.current_streak(session, uid)
        first = await xp.award(session, uid, "mock_interview", ref_id="today")
        second = await xp.award(session, uid, "improvement", ref_id="today2")
        return before, [e.kind for e in first], [e.kind for e in second]

    assert db(week) == (6, ["mock_interview", "seven_day_streak"], ["improvement"])


def test_consent_routes(client, make_user):
    owner = make_user("Owner", "educator")
    code = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "T"}))["code"]
    base = f"/api/sessions/{code}/consent"
    assert ok(client.get(base))["given"] is False
    body = {"user_id": owner, "names": ["Group"], "providers": ["gemini", "gemini"]}
    assert client.put(base, json={**body, "names": ["  "]}).status_code == 400
    assert client.put(base, json={**body, "providers": ["nope"]}).status_code == 400
    assert ok(client.put(base, json=body))["providers"] == ["gemini"]
    assert ok(client.put(base, json=body))["given"]
    assert ok(client.get(base, params={"user_id": owner}))["names"] == ["Group"]
    hidden = ok(client.get(base))
    assert hidden["given"] and hidden["names"] == []
    assert ok(client.delete(base, params={"user_id": owner})) == {"given": False}
    assert ok(client.delete(base, params={"user_id": owner})) == {"given": False}
    for method, path in (("put", "/api/consent"),):
        assert client.put(path, json={"names": ["A"], "providers": ["gemini"]}).status_code == 400
    assert client.delete("/api/consent").status_code == 400
    assert client.get("/api/consent").status_code == 400
    assert client.get("/api/egress").status_code == 400
    ok(client.put("/api/consent", json=body))
    assert ok(client.get("/api/consent", params={"user_id": owner}))["given"]
    assert ok(client.get("/api/egress", params={"user_id": owner}))["total_bytes"] == 0
    ok(client.delete("/api/consent", params={"user_id": owner}))


def test_data_log(client, run, db, monkeypatch, make_user):
    uid = make_user("Log")
    ok(client.put("/api/consent", json={"user_id": uid, "names": ["A"], "providers": ["cohere"]}))
    datalog._consent.clear()
    run(datalog.load_consents)
    assert datalog._consent[uid] == {"cohere"}

    async def write():
        with datalog.scope(f"user:{uid}"):
            await datalog.record("cohere", "x" * 200, 5)

    run(write)
    assert ok(client.get("/api/egress", params={"user_id": uid}))["total_bytes"] == 5

    class Broken:
        def __call__(self):
            raise RuntimeError("no database")

    monkeypatch.setattr(datalog, "SessionLocal", Broken())
    run(datalog.record, "cohere", "p", 1)


def test_database_helpers(monkeypatch):
    made = []
    monkeypatch.setattr(database, "create_async_engine", lambda url, **kw: made.append(kw) or url)
    database._make_engine("postgresql+asyncpg://h/d")
    assert made[0]["pool_pre_ping"]
    column = database.UTCDateTime()
    assert column.process_result_value(datetime(2026, 1, 1), None).tzinfo is timezone.utc
    assert column.process_result_value(None, None) is None


class Conn:
    def __init__(self, dialect="postgresql", extension=True, fail=()):
        self.dialect = type("D", (), {"name": dialect})
        self.extension, self.fail, self.run = extension, fail, []

    def execute(self, statement):
        sql = str(statement)
        if "pg_extension" in sql:
            return type("R", (), {"scalar": lambda _: 1 if self.extension else None})()
        if any(table in sql for table in self.fail):
            raise SQLAlchemyError("nope")
        self.run.append(sql)

    def begin_nested(self):
        from contextlib import nullcontext
        return nullcontext()


def test_hypertable_creation():
    for conn, expected in ((Conn("sqlite"), 0), (Conn(extension=False), 0), (Conn(), 2),
                           (Conn(fail=("egress_log",)), 1)):
        database._make_hypertables(conn)
        assert len(conn.run) == expected


@pytest.fixture
def engines(monkeypatch):
    before = database.engine

    class Engine:
        def __init__(self, url):
            self.url, self.disposed = url, False

        async def dispose(self):
            self.disposed = True

    made, prepared = [], []

    def make(url):
        engine = Engine(url)
        made.append(engine)
        return engine

    async def prepare(target):
        prepared.append(target)
        if getattr(target, "url", "") == "bad":
            raise ConnectionError

    monkeypatch.setattr(database, "_make_engine", make)
    monkeypatch.setattr(database, "_prepare", prepare)
    yield made, prepared
    database.engine, database.tiger_error = before, None
    database.SessionLocal.configure(bind=before)


def test_choosing_the_database(run, setting, monkeypatch, engines):
    made, prepared = engines
    before = database.engine
    monkeypatch.setattr(database, "reachable", lambda url: url != "down")
    setting(tiger_url="down")
    run(database.init_db)
    assert database.tiger_error == "unreachable" and prepared == [before]
    setting(tiger_url="bad")
    run(database.init_db)
    assert database.tiger_error == "ConnectionError" and made[-1].disposed and prepared[-1] is before

    def explode(url):
        raise ValueError

    monkeypatch.setattr(database, "_make_engine", explode)
    run(database.init_db)
    assert database.tiger_error == "ValueError"


def test_switching_to_tiger_or_sqlite(run, setting, monkeypatch, engines):
    made, prepared = engines
    monkeypatch.setattr(database.SessionLocal, "configure", lambda **kw: None)
    monkeypatch.setattr(database, "reachable", lambda url: url == "tiger")
    setting(tiger_url="tiger")
    run(database.init_db)
    assert database.engine.url == "tiger" and database.tiger_error is None
    setting(tiger_url="", database_url="down")
    run(database.init_db)
    assert database.engine.url.startswith("sqlite+aiosqlite:///") and prepared[-1] is database.engine


def test_hypertable_listing(run, monkeypatch):
    assert run(database.hypertables) == []

    class Connection:
        def __init__(self, extension):
            self.extension = extension

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def scalar(self, _):
            return self.extension

        async def execute(self, _):
            return [("xp_events",), ("other",), ("egress_log",)]

    def engine(extension):
        return type("E", (), {"dialect": type("D", (), {"name": "postgresql"}),
                              "connect": lambda self: Connection(extension)})()

    monkeypatch.setattr(database, "engine", engine(None))
    assert run(database.hypertables) == []
    monkeypatch.setattr(database, "engine", engine(1))
    assert run(database.hypertables) == ["egress_log", "xp_events"]


def test_storage_check(run, setting, monkeypatch):
    good, detail = run(check.check_storage)
    assert good and detail.startswith("sqlite+aiosqlite can write")
    monkeypatch.setattr(check, "backend_name", lambda: "postgresql+asyncpg")

    async def timed():
        return ["egress_log"]

    monkeypatch.setattr(check, "hypertables", timed)
    assert "Hypertables: egress_log. Plain tables: xp_events." in run(check.check_storage)[1]
    monkeypatch.setattr(check.database, "tiger_error", "unreachable")
    assert not run(check.check_storage)[0]
    monkeypatch.setattr(check.database, "tiger_error", None)
    real = check.SessionLocal
    opened = []

    def forgetful():
        session = real()
        opened.append(session)
        if len(opened) > 1:
            async def nothing(*_):
                return None
            session.get = nothing
        return session

    monkeypatch.setattr(check, "SessionLocal", forgetful)
    assert run(check.check_storage) == (False, "The test rows could not be read back.")
    setting(database_url="postgresql+asyncpg://u:hunter2@h/d", gemini_api_key="sk-secret")

    async def fail():
        raise RuntimeError("hunter2 sk-secret")

    monkeypatch.setattr(check, "init_db", fail)
    assert run(check.check_storage) == (False, "RuntimeError: [password] [key]")


def test_provider_checks(run, setting, monkeypatch, web):
    setting(offline_only=True)
    assert "OFFLINE_ONLY" in run(check.check, "gemini")[1]
    assert run(check.check, "storage")[0]
    setting(offline_only=False)
    for provider, hint in (("cohere", "COHERE"), ("elevenlabs", "ELEVENLABS"), ("gemini", "No key"),
                           ("recommendation", "Set an AI provider key")):
        assert hint in run(check.check, provider)[1]

    async def billed():
        return True, "billing fine"

    monkeypatch.setattr(billing, "check", billed)
    assert run(check.check, "billing") == (True, "billing fine")
    setting(cohere_api_key="c", elevenlabs_api_key="e", gemini_api_key="g")
    web.on("/v2/embed", body={"embeddings": {"float": [[1.0]]}})
    assert run(check.check, "cohere")[0]
    web.on("/v2/embed", status=500, body={})
    assert not run(check.check, "cohere")[0]
    web.on("text-to-speech", content=b"mp3")
    assert run(check.check, "elevenlabs")[0]
    web.on("text-to-speech", status=500, content=b"")
    assert not run(check.check, "elevenlabs")[0]
    replies = ['{"reply": "ok"}', None, '{"recommendation": "Revisit it.", "why": "Many missed it."}',
               '{"recommendation": "Fix 9999%.", "why": "x"}', "junk"]

    async def answer(*_):
        return replies.pop(0)

    monkeypatch.setitem(check.llm._CALLS, "gemini", answer)
    assert run(check.check, "gemini") == (True, "gemini answered.")
    assert not run(check.check, "gemini")[0]
    assert "Revisit it." in run(check.check, "recommendation")[1]
    assert "9999" in run(check.check, "recommendation")[1]
    assert not run(check.check, "recommendation")[0]


def test_check_command_line(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["check", "nothing"])
    assert check.main() == 2

    async def result(provider):
        return provider == "gemini", provider

    monkeypatch.setattr(check, "check", result)
    monkeypatch.setattr(sys, "argv", ["check"])
    assert check.main() == 0
    monkeypatch.setattr(sys, "argv", ["check", "openai"])
    assert check.main() == 1
    assert "failed: openai" in capsys.readouterr().out


def test_database_command(monkeypatch, capsys):
    async def fine():
        return None

    class Engine:
        def connect(self):
            class Connection:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, *_):
                    return False

                async def execute(self, _):
                    return None

            return Connection()

    monkeypatch.setattr(check_db, "init_db", fine)
    monkeypatch.setattr(check_db, "engine", Engine())
    assert asyncio.run(check_db.main()) == 0

    async def broken():
        raise OSError

    monkeypatch.setattr(check_db, "init_db", broken)
    assert asyncio.run(check_db.main()) == 1
    assert "Database check failed" in capsys.readouterr().out


def run_module(name, monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", [name, *args])
    sys.modules.pop(name, None)
    with pytest.raises(SystemExit) as stop:
        runpy.run_module(name, run_name="__main__")
    return stop.value.code


def test_module_entry_points(monkeypatch):
    assert run_module("app.check", monkeypatch, "nothing") == 2
    assert run_module("app.check_db", monkeypatch) == 0
    assert run_module("app.facilitator", monkeypatch) == 1
    assert run_module("app.socratic_agent", monkeypatch, "--recreate") == 1
    monkeypatch.setattr(uploadscan, "fetch_nsfw_model", lambda: (_ for _ in ()).throw(OSError("no network")))
    assert run_module("app.wc.fetch_nsfw", monkeypatch) == 1


def test_model_download_command(monkeypatch, capsys):
    monkeypatch.setattr(uploadscan, "fetch_nsfw_model", lambda: ("model.onnx", "abc"))
    monkeypatch.setattr(uploadscan, "nsfw_available", lambda: (True, ""))
    assert fetch_nsfw.main() == 0
    monkeypatch.setattr(uploadscan, "nsfw_available", lambda: (False, "needs onnxruntime"))
    assert fetch_nsfw.main() == 1
    assert "needs onnxruntime" in capsys.readouterr().out


@pytest.mark.parametrize("module", [facilitator, socratic_agent])
def test_voice_agent_setup(module, run, setting, web, capsys):
    setting(elevenlabs_facilitator_agent_id="", elevenlabs_socratic_agent_id="")
    module._saved_path().unlink(missing_ok=True)
    assert run(module._main, False) == 1
    setting(elevenlabs_api_key="e")
    assert module.agent_id() is None and not module.available()
    tts = module.payload([])["conversation_config"]["tts"]
    assert (tts["stability"], tts["similarity_boost"], tts["speed"]) == (0.4, 0.75, 1.0)
    web.on("/v1/convai/tools", body={"id": "tool"})
    web.on("/v1/convai/agents/create", body={"agent_id": "agent-1"})
    web.on("get-signed-url", body={"signed_url": "wss://x"})
    assert run(module._main, False) == 0
    assert module.agent_id() == "agent-1" and module.available()
    created = len(web.calls)
    assert run(module._main, False) == 0 and len(web.calls) == created + 1
    setting(elevenlabs_stability=0.9, elevenlabs_speed=1.1)
    assert module.agent_id() == "agent-1" and module.available()
    setting(elevenlabs_voice_id="another-voice")
    assert module.agent_id() is None
    setting(elevenlabs_stability=0.4, elevenlabs_speed=1.0, elevenlabs_voice_id="JBFqnCBsd6RMkjVDRZzb")
    setting(elevenlabs_api_key="another")
    assert module.agent_id() is None
    module._saved_path().write_text("not json")
    assert module.agent_id() is None
    web.on("get-signed-url", status=401, body={})
    assert run(module._main, True) == 1
    web.on("/v1/convai/agents/create", body={})
    assert run(module._main, True) == 1
    out = capsys.readouterr().out
    assert "HTTPStatusError 401" in out and "(ValueError)" in out
    module._saved_path().unlink()
    name = "elevenlabs_facilitator_agent_id" if module is facilitator else "elevenlabs_socratic_agent_id"
    setting(**{name: "fixed"})
    assert module.agent_id() == "fixed"
