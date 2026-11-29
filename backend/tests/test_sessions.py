import pytest

from app import facilitator
from app.ai import schemas
from app.db import ChainSession, GameDoc
from app.routers import sessions
from app.services import knowledge_dna, storage

from .conftest import ok
from .test_games import HEAT, RIGHT, WRONG, ai, chain

AGENT = {"x-whisper-client": "agent"}


def turn(client, code, user, text, **data):
    return client.post(f"/api/sessions/{code}/turns", data={"user_id": user, "text": text, **data})


def room(client, make_user, **extra):
    owner = make_user("Lee", "educator")
    return owner, chain(client, owner, **extra)


def test_setting_up_a_room(client, make_user):
    owner, other = make_user("Lee", "educator"), make_user("Other")
    made = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "  ", "visibility": "public",
                                                 "course": "  Physics   1 "}))
    code = made["code"]
    assert made["topic"] == "Untitled" and made["course"] == "Physics 1"
    assert any(s["code"] == code for s in ok(client.get("/api/sessions"))) is False
    assert client.get("/api/sessions/NOPE0").status_code == 404
    base = f"/api/sessions/{code}"
    assert client.put(f"{base}/key-points", json={"user_id": owner, "key_points": HEAT}).status_code == 409
    assert client.get(f"{base}/handoff", params={"user_id": owner}).status_code == 409
    assert client.post(f"{base}/reference", data={"user_id": other, "text": RIGHT}).status_code == 403
    assert client.post(f"{base}/reference", data={"user_id": owner, "text": "short"}).status_code == 400
    assert client.post(f"{base}/reference", data={"user_id": owner}).status_code == 400
    ok(client.post(f"{base}/reference", data={"user_id": owner, "text": RIGHT}))
    assert client.put(f"{base}/key-points", json={"user_id": owner, "key_points": ["  "]}).status_code == 422
    ok(client.put(f"{base}/key-points", json={"user_id": owner, "key_points": HEAT}))
    assert any(s["code"] == code for s in ok(client.get("/api/sessions")))
    assert client.put(f"{base}/course", json={"user_id": other, "course": "x"}).status_code == 403
    assert ok(client.put(f"{base}/course", json={"user_id": owner, "course": " "}))["course"] is None
    assert client.get(f"{base}/handoff").status_code == 404
    opening = ok(client.get(f"{base}/handoff", params={"user_id": other}))
    assert opening["from"] == "AI participant (jargon)" and opening["is_ai"] and opening["turn_index"] == 1
    assert opening["transcript"] != RIGHT and "ceteris paribus" in opening["transcript"]
    assert client.post(f"{base}/finish", json={"user_id": owner}).status_code == 409
    seen = ok(client.get(base, params={"user_id": other}))
    assert seen["reference_text"] is None and seen["key_points"] == [] and seen["seats"] is None
    ok(turn(client, code, other, RIGHT))
    assert client.get(f"{base}/handoff", params={"user_id": other}).status_code == 409
    assert ok(client.get(f"{base}/handoff", params={"user_id": owner}))["turn_index"] == 2
    assert client.put(f"{base}/key-points", json={"user_id": owner, "key_points": HEAT}).status_code == 409
    assert client.post(f"{base}/reference", data={"user_id": owner, "text": RIGHT}).status_code == 409
    assert turn(client, code, other, RIGHT).status_code == 409
    assert client.get(f"{base}/dna", params={"user_id": other}).status_code == 403
    assert client.post(f"{base}/replay", json={"user_id": other}).status_code == 403
    assert client.post(f"{base}/repairs", data={"user_id": other, "text": RIGHT}).status_code == 409
    assert client.put(f"{base}/verdicts", json={"user_id": owner, "turn_id": "x", "key_point_id": "y"}).status_code == 409
    assert ok(client.post(f"{base}/finish", json={"user_id": owner}))["status"] == "repair"
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    assert turn(client, code, owner, RIGHT).status_code == 409
    assert client.post(f"{base}/ai-turns", json={"user_id": owner}).status_code == 409
    assert client.post(f"{base}/fill-ai", json={"user_id": owner}).status_code == 409


def test_offline_rooms_are_closed_to_agents(client, make_user):
    owner, code = room(client, make_user, offline=True)
    assert client.get(f"/api/sessions/{code}", headers=AGENT).status_code == 403


def test_audio_turns(client, make_user, setting, web):
    owner, code = room(client, make_user)
    student = make_user("Speaker")
    url = f"/api/sessions/{code}/turns"
    send = lambda name="a.webm", **data: client.post(url, data={"user_id": student, **data},
                                                     files={"audio": (name, b"sound")})
    assert send().status_code == 400
    assert send("a.exe", consent="true").status_code == 400
    assert send(consent="true").status_code == 503
    setting(elevenlabs_api_key="e")
    web.on("speech-to-text", status=500, body={})
    assert send(consent="true").status_code == 502
    web.on("speech-to-text", body={"text": ""})
    assert send(consent="true").status_code == 422
    web.on("speech-to-text", body={"text": RIGHT, "language_probability": 0.8})
    spoken = ok(send(consent="true"))
    assert spoken["input_mode"] == "audio" and spoken["transcription_confidence"] == 0.8
    assert client.get(spoken["audio_url"]).content == b"sound"
    setting(elevenlabs_api_key="")
    other = make_user("Typed")
    typed = ok(client.post(url, data={"user_id": other, "text": WRONG, "consent": "true"},
                           files={"audio": ("b.webm", b"x")}))
    assert typed["transcript"] == WRONG and typed["audio_url"]
    ok(client.delete(f"/api/sessions/{code}", params={"user_id": owner}))
    assert client.get(spoken["audio_url"]).status_code == 404


def test_translated_turn(client, make_user):
    owner, code = room(client, make_user)
    made = ok(turn(client, code, make_user("Es"), "Una bomba mueve calor", lang="es"))
    assert made["lang"] == "es" and made["translation"] and "Needs review" in made["transcription_concerns"]


def test_named_seats(client, make_user, db):
    owner, a, b = make_user("Lee", "educator"), make_user("Ana"), make_user("Bo")
    code = chain(client, owner, mode="seats", max_turns=4)
    base = f"/api/sessions/{code}"
    sit = lambda user, name: client.post(f"{base}/seats", json={"user_id": user, "name": name})
    assert turn(client, code, a, RIGHT).status_code == 409
    assert ok(sit(a, "Ana"))["seat"] == 1  # seat 0 went to the AI participant who opens the chain
    assert ok(sit(a, "ana"))["seat"] == 1
    assert ok(sit(owner, "Ana"))["seat"] == 1
    assert sit(b, "ANA").status_code == 409
    assert ok(sit(owner, "Priya"))["seat"] == 2
    assert ok(sit(owner, "Lee"))["seat"] == 3
    assert ok(sit(b, "Bo"))["seat"] == 4
    assert sit(make_user("Late"), "Late").status_code == 409
    assert client.post(f"{base}/ai-turns", json={"user_id": owner}).status_code == 409
    assert turn(client, code, b, RIGHT).status_code == 403
    assert client.post(f"{base}/fill-ai", json={"user_id": owner}).status_code == 409
    ok(turn(client, code, a, RIGHT))
    assert client.delete(f"{base}/seats/0", params={"user_id": owner}).status_code == 404
    assert client.delete(f"{base}/seats/1", params={"user_id": a}).status_code == 404
    assert client.delete(f"{base}/seats/-1", params={"user_id": a}).status_code == 404
    assert client.delete(f"{base}/seats/9", params={"user_id": a}).status_code == 404
    assert client.delete(f"{base}/seats/4", params={"user_id": a}).status_code == 403
    assert ok(turn(client, code, owner, RIGHT))["user_id"] is None
    assert ok(turn(client, code, owner, RIGHT))["user_id"] == owner
    view = ok(client.delete(f"{base}/seats/4", params={"user_id": b}))
    assert view["seats"][4] is None
    filled = ok(client.post(f"{base}/fill-ai", json={"user_id": owner}))
    assert filled["filled"] == 1 and filled["session"]["status"] == "repair"
    assert sit(a, "Ana").status_code == 409
    open_room = chain(client, owner)
    assert client.post(f"/api/sessions/{open_room}/seats", json={"user_id": a, "name": "A"}).status_code == 409


def test_filling_a_full_chain(client, make_user, db):
    owner, code = room(client, make_user)

    async def shrink(s):
        from sqlalchemy import select
        found = await s.scalar(select(ChainSession).where(ChainSession.code == code))
        found.max_turns = 0

    db(shrink)
    assert client.post(f"/api/sessions/{code}/fill-ai", json={"user_id": owner}).json()["detail"] == \
        "The chain is already full"


def test_after_the_chain(client, make_user, monkeypatch, setting, web, db):
    owner, code = room(client, make_user)
    student, outsider = make_user("Stu"), make_user("Out")
    base = f"/api/sessions/{code}"
    first = ok(turn(client, code, student, RIGHT))
    second = ok(client.post(f"{base}/ai-turns", json={"user_id": student, "style": "wrong_assumption"}))
    assert second["is_ai"] and "changes" in second
    point, other_point = (p["id"] for p in ok(client.get(base, params={"user_id": owner}))["key_points"])

    dna = ok(client.get(f"{base}/dna", params={"user_id": student}))
    replay = ok(client.post(f"{base}/replay", json={"user_id": student}))
    assert replay["items"] and not replay["voiced"]
    setting(elevenlabs_api_key="e")
    web.on("text-to-speech", content=b"mp3")
    assert ok(client.post(f"{base}/replay", json={"user_id": student}))["voiced"]
    setting(elevenlabs_api_key="")

    pack = ok(client.post(f"{base}/turns/{second['id']}/tutor", json={"user_id": student}))
    assert pack["turn_id"] == second["id"]
    assert client.post(f"{base}/turns/nope/tutor", json={"user_id": student}).status_code == 404

    assert client.get(f"{base}/brief", params={"user_id": outsider}).status_code == 403
    brief = ok(client.get(f"{base}/brief", params={"user_id": student}))
    assert "AI participant" in brief["brief"] and brief["points"][0]["point_id"] == "p1"
    assert "kept through every step" in brief["brief"] or "first changed" in brief["brief"]

    cell = {"user_id": student, "turn_id": second["id"], "key_point_id": point}
    assert client.put(f"{base}/verdicts", json={**cell, "turn_id": "x"}).status_code == 404
    assert client.put(f"{base}/verdicts", json={**cell, "status": "retained", "reason": " "}).status_code == 422
    ok(client.put(f"{base}/verdicts", json=cell))
    changed = ok(client.put(f"{base}/verdicts", json={**cell, "status": "partial", "reason": "heard it"}))
    ok(client.put(f"{base}/verdicts", json={**cell, "status": "retained", "reason": "again"}))
    reverted = ok(client.put(f"{base}/verdicts", json=cell))
    assert changed["key_points"][0]["cells"][2]["overridden"]
    assert not reverted["key_points"][0]["cells"][2]["overridden"]

    ask = lambda key: client.post(f"{base}/ask", json={"user_id": student, "key_point_id": key, "question": "Why?"})
    assert ask("zzz").status_code == 404
    answers = [ok(ask(point)), ok(ask(other_point))]
    assert all(a["answered_by"] == "offline rules" for a in answers)
    ai(monkeypatch, sessions, replies={schemas.GuideReply: {"reply": "Listen again"}})
    assert ok(ask(point)) == {"reply": "Listen again", "answered_by": "fake"}

    assert client.post(f"{base}/facilitator", json={"user_id": student}).status_code == 503
    setting(elevenlabs_api_key="e", elevenlabs_facilitator_agent_id="agent")
    web.on("get-signed-url", body={"signed_url": "wss://x"})
    assert ok(client.post(f"{base}/facilitator", json={"user_id": student}))["signed_url"] == "wss://x"
    web.on("get-signed-url", status=500, body={})
    assert client.post(f"{base}/facilitator", json={"user_id": student}).status_code == 502
    setting(require_cloud_consent=True)
    assert client.post(f"{base}/facilitator", json={"user_id": student}).status_code == 403
    setting(require_cloud_consent=False, elevenlabs_api_key="", elevenlabs_facilitator_agent_id="")

    assert client.get(f"{base}/data-log", params={"user_id": student}).status_code == 403
    assert ok(client.get(f"{base}/data-log", params={"user_id": owner}))
    assert "data_log" in ok(client.get(f"{base}/report", params={"user_id": owner}))
    assert "data_log" not in ok(client.get(f"{base}/report", params={"user_id": student}))

    repair = lambda user, text, **data: client.post(f"{base}/repairs", data={"user_id": user, "text": text, **data})
    assert repair(outsider, RIGHT).status_code == 403
    poor = ok(repair(student, "Nothing useful here at all"))
    assert not poor["success"] and poor["xp_awarded"] == []
    reverse = ok(repair(student, RIGHT, kind="reverse_whisper"))
    assert reverse["success"] and reverse["session_status"] == "repair"
    group = ok(repair(owner, RIGHT))
    assert group["session_status"] == "complete" and {e["kind"] for e in group["xp_awarded"]} >= {"group_challenge"}
    assert ok(repair(student, RIGHT))["session_status"] == "complete"
    assert ok(client.get(f"{base}/dna", params={"user_id": student}))["key_points"][0]["repair_status"] == "retained"

    ok(client.post("/api/boss", json={"user_id": owner, "offline": False}))
    keep = ok(client.post("/api/boss", json={"user_id": student}))
    session_id = ok(client.get(base, params={"user_id": owner}))["id"]

    async def attach(s):
        s.add(GameDoc(id="bossdoc", kind="boss", data={"session": session_id}))

    db(attach)
    assert client.delete(base, params={"user_id": student}).status_code == 403
    assert ok(client.delete(base, params={"user_id": owner})) == {"deleted": code}
    assert db(lambda s: s.get(GameDoc, "bossdoc")) is None
    assert ok(client.get(f"/api/boss/{keep['id']}"))
    assert first["id"]


def test_offline_room_has_no_facilitator(client, make_user):
    owner, code = room(client, make_user, offline=True)
    student = make_user("Stu")
    for _ in range(1):
        ok(turn(client, code, student, WRONG))
    ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": owner}))
    assert client.post(f"/api/sessions/{code}/facilitator", json={"user_id": student}).status_code == 409


def test_websocket_updates(client, make_user):
    owner, code = room(client, make_user)
    with client.websocket_connect("/ws/sessions/NOPE0") as ws:
        assert ws.receive_json()["data"]["message"] == "Session not found"
    with client.websocket_connect(f"/ws/sessions/{code.lower()}") as ws:
        ws.send_text("ping")
        ok(turn(client, code, make_user("Ws"), RIGHT))
        assert ws.receive_json()["data"]["turn_count"] == 2


def test_analysis_with_a_model(client, run, monkeypatch, setting, web):
    ai(monkeypatch, knowledge_dna, replies={
        schemas.ExtractedKeyPoints: {"key_points": ["a"] * 10},
        schemas.TurnAnalysis: {"results": [{"key_point_index": 0, "status": "retained", "evidence": "e", "note": "n"}],
                               "transcription_concerns": "c", "summary": "s"},
        schemas.ReplayLine: {"narration": "N", "question": "Q?"}})
    assert run(knowledge_dna.extract_key_points, "t", "text") == (["a"] * 8, "fake")

    class Point:
        def __init__(self, i, text):
            self.id, self.text, self.wrong = i, text, None

    results, concerns, summary, provider = run(knowledge_dna.analyse_text, "t", [Point("1", "a"), Point("2", "b")],
                                               "", "text")
    assert [r.status for r in results] == ["retained", "omitted"] and provider == "fake" and concerns == "c"
    assert run(knowledge_dna.replay_line, "t", "k", {"turn_index": 0, "before": "b", "after": "a",
                                                     "status": "partial", "note": "n"}) == "N Q?"
    monkeypatch.undo()
    line = run(knowledge_dna.replay_line, "t", "K.", {"turn_index": 20, "before": "", "after": "",
                                                      "status": "retained", "note": None})
    assert line.startswith("At the #21 recording, the idea that k changed.")


def test_paraphrase_assist(run, setting, web):
    class Point:
        id, wrong = "1", None
        text = "Entropy of an isolated system never decreases"

    setting(cohere_api_key="c")
    web.on("/v2/embed", body={"embeddings": {"float": [[1, 0], [0, 1], [1, 0]]}})
    results, _, _, provider = run(knowledge_dna.analyse_text, "t", [Point()], "",
                                  "Cats sleep. A closed system only gains disorder.")
    assert provider == "heuristic+cohere" and results[0].status == "retained"
    web.on("/v2/embed", body={"embeddings": {"float": [[1, 0], [0, 1], [0, 1]]}})
    results = run(knowledge_dna.analyse_text, "t", [Point()], "", "Cats sleep. Dogs run.")[0]
    assert results[0].status != "retained"
    web.on("/v2/embed", body={"embeddings": {"float": [[1, 0], [0, 1]]}})
    results = run(knowledge_dna.analyse_text, "t", [Point()], "", "A closed system only gains disorder.")[0]
    assert results[0].status != "retained"
    web.on("/v2/embed", status=500, body={})
    assert run(knowledge_dna.analyse_text, "t", [Point()], "", "Cats sleep.")[3] == "heuristic"


def test_browser_sign_in(client, setting, monkeypatch, make_user):
    import time
    from datetime import datetime, timedelta, timezone

    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    from app import auth, websession

    assert client.get("/auth/login").status_code == 404
    uid = make_user("Cookie")
    setting(auth0_domain="t.auth0.test", auth0_client_id="cid", auth0_client_secret="sec",
            auth0_audience="", base_url="http://localhost:5173")
    assert not websession._secure()
    client.cookies.clear()
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(auth, "_jwks_client", lambda: type("K", (), {
        "get_signing_key_from_jwt": lambda self, token: type("S", (), {"key": key.public_key()})()})())
    claims = {"sub": "auth0|c", "aud": "cid", "iss": "https://t.auth0.test/", "iat": datetime.now(timezone.utc),
              "exp": datetime.now(timezone.utc) + timedelta(hours=1), "nickname": "Nick"}
    token = jwt.encode({**claims, "nonce": "wrong"}, key, algorithm="RS256")
    with pytest.raises(jwt.InvalidTokenError):
        websession._verify_id_token(token, "right")
    assert websession._unsign(websession._sign({"kind": "x", "exp": int(time.time()) + 5}), "y") is None
    assert websession._unsign("junk", "y") is None
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/token").status_code == 401
    client.get("/auth/logout", follow_redirects=False)
    assert "took too long" in client.get("/auth/callback").text
    start = client.get("/auth/login?to=%23%2Fclass", follow_redirects=False)
    pending = websession._unsign(client.cookies.get("wc_login"), "pending")
    assert start.status_code == 302 and "audience" not in start.headers["location"]
    assert "state mismatch" in client.get("/auth/callback?state=nope&code=c").text
    assert "denied" in client.get(f"/auth/callback?state={pending['state']}&error_description=denied").text
    assert "no code" in client.get(f"/auth/callback?state={pending['state']}").text
    done = f"/auth/callback?state={pending['state']}&code=c"

    async def refuse(code):
        raise ValueError

    monkeypatch.setattr(websession, "_exchange", refuse)
    assert "could not be verified (ValueError)" in client.get(done).text
    monkeypatch.undo()
    monkeypatch.setattr(auth, "_jwks_client", lambda: type("K", (), {
        "get_signing_key_from_jwt": lambda self, token: type("S", (), {"key": key.public_key()})()})())

    import httpx

    real = httpx.AsyncClient.__init__
    token = jwt.encode({**claims, "nonce": pending["nonce"]}, key, algorithm="RS256")

    def init(self, *args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(
            lambda request: httpx.Response(200, json={"id_token": token, "access_token": "at"}))
        real(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", init)
    setting(auth0_allowed_emails=frozenset({"someone@x.test"}))
    assert client.get(done).status_code == 403
    setting(auth0_allowed_emails=frozenset(), auth0_audience="api")
    assert "audience=api" in client.get("/auth/login?to=https://evil.test", follow_redirects=False).headers["location"]
    pending = websession._unsign(client.cookies.get("wc_login"), "pending")
    token = jwt.encode({**claims, "nonce": pending["nonce"]}, key, algorithm="RS256")
    websession._tokens["stale"] = ("old", 0)
    back = client.get(f"/auth/callback?state={pending['state']}&code=c", follow_redirects=False)
    assert back.headers["location"] == "http://localhost:5173/" and "stale" not in websession._tokens
    assert websession._back("#/class") == "http://localhost:5173/#/class"
    assert client.get("/auth/me").json()["name"] == "Nick"
    assert client.get("/auth/token").json() == {"access_token": "at"}
    setting(auth0_audience="")
    client.get("/auth/login", follow_redirects=False)
    pending = websession._unsign(client.cookies.get("wc_login"), "pending")
    token = jwt.encode({**claims, "nonce": pending["nonce"]}, key, algorithm="RS256")
    stored = len(websession._tokens)
    client.get(f"/auth/callback?state={pending['state']}&code=c", follow_redirects=False)
    assert len(websession._tokens) == stored
    assert client.get("/auth/token").status_code in (401, 404)
    setting(auth0_audience="api")
    client.get("/auth/login", follow_redirects=False)
    pending = websession._unsign(client.cookies.get("wc_login"), "pending")
    token = jwt.encode({**claims, "nonce": pending["nonce"]}, key, algorithm="RS256")
    client.get(f"/auth/callback?state={pending['state']}&code=c", follow_redirects=False)
    assert client.get("/api/me").status_code == 404
    assert client.post("/api/me", headers={"origin": "https://evil.test"}).status_code == 403
    assert client.post("/api/me", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    made = ok(client.post("/api/me", headers={"origin": "http://localhost:5173"}))
    assert made["id"] != uid
    websession._tokens.clear()
    assert client.get("/auth/token").status_code == 404
    out = client.get("/auth/logout", follow_redirects=False)
    assert "v2/logout" in out.headers["location"]
    setting(base_url="https://app.example.test")
    assert websession._secure()
    client.cookies.clear()
