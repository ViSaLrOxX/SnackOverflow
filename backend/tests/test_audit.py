import asyncio
import time
from weakref import WeakValueDictionary

import pytest
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from app import auth, datalog, socketauth, websession
from app.ai import llm
from app.ai.schemas import ReplayLine
from app.db import GameDoc, Interview, XPEvent
from app.routers import sessions
from app.services import realtime, storage, tutor, voice, xp
from app.services.realtime import Hub, named_lock

from .conftest import ok

HEAT = ["A heat pump moves heat | wrong: creates heat", "It uses electricity"]
RIGHT = "A heat pump moves heat. It uses electricity."
UNRELATED = "My cat enjoys sleeping on the windowsill."
NOTICE = "Copyright 2024 Pearson. All rights reserved. Heat pumps move heat."
OUTSIDERS = "Only the lecturer and the people in this chain can do this"
AGENT = {"x-whisper-client": "agent"}


def room(client, make_user, **extra):
    owner = make_user("Lee", "educator")
    body = {"owner_id": owner, "topic": "Heat", "max_turns": 3, **extra}
    code = ok(client.post("/api/sessions", json=body))["code"]
    base = f"/api/sessions/{code}"
    ok(client.post(f"{base}/reference", data={"user_id": owner, "text": RIGHT}))
    ok(client.put(f"{base}/key-points", json={"user_id": owner, "key_points": HEAT}))
    return owner, code, base


def say(client, base, user, text=RIGHT):
    state = ok(client.get(base, params={"user_id": user}))
    return client.post(f"{base}/turns", data={"user_id": user, "turn_index": len(state["turns"]), "text": text})


def speak(client, base, user, name="a.webm", text=RIGHT):
    state = ok(client.get(base, params={"user_id": user}))
    return client.post(f"{base}/turns", data={"user_id": user, "turn_index": len(state["turns"]), "text": text, "consent": "true"},
                       files={"audio": (name, b"sound")})


def view(client, base, user=None):
    return ok(client.get(base, params={"user_id": user} if user else {}))


def stored(session_id):
    folder = storage.settings.storage_dir / session_id
    return sorted(p.name for p in folder.glob("*")) if folder.exists() else []


def test_private_results_belong_to_the_people_in_the_chain(client, make_user):
    owner, code, base = room(client, make_user)
    speaker, outsider = make_user("Ann"), make_user("Out")
    turn = ok(say(client, base, speaker))
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    for stranger in (outsider, None):
        seen = view(client, base, stranger)
        assert seen["revealed"] is False and seen["key_points"] == [] and seen["repairs"] == []
        assert seen["reference_text"] is None and "transcript" not in seen["turns"][0]
    for url, call in ((f"{base}/dna?user_id={outsider}", client.get), (f"{base}/brief?user_id={outsider}", client.get)):
        assert call(url).json()["detail"] == OUTSIDERS
    for url in (f"{base}/replay", f"{base}/turns/{turn['id']}/tutor"):
        assert client.post(url, json={"user_id": outsider}).json()["detail"] == OUTSIDERS
    mine = view(client, base, speaker)
    assert mine["revealed"] and mine["key_points"] and mine["turns"][0]["changes"]


def test_a_finished_open_room_can_be_read_with_the_code(client, make_user):
    owner, code, base = room(client, make_user, visibility="public")
    ok(say(client, base, make_user("Ann")))
    assert view(client, base)["revealed"] is False
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    seen = view(client, base, make_user("Out"))
    assert seen["revealed"] and seen["turns"][0]["transcript"] == RIGHT


def test_comparisons_and_key_points_wait_for_the_end(client, make_user):
    owner, code, base = room(client, make_user, max_turns=2)
    ann, bo = make_user("Ann"), make_user("Bo")
    mine = ok(say(client, base, ann))
    assert mine["transcript"] == RIGHT
    assert not {"changes", "summary", "planted_change", "analysed_by"} & set(mine)
    seen = view(client, base, ann)
    assert seen["key_points"] == [] and "changes" not in seen["turns"][0] and seen["turns"][0]["transcript"]
    assert view(client, base, owner)["turns"][0]["changes"]
    tutor_url = f"{base}/turns/{mine['id']}/tutor"
    assert client.post(tutor_url, json={"user_id": ann}).json()["detail"] == "The tutor opens when the chain finishes"
    assert client.post(f"{base}/replay", json={"user_id": ann}).status_code == 403
    last = ok(say(client, base, bo))
    assert last["changes"] and view(client, base, ann)["turns"][0]["changes"]
    ok(client.post(tutor_url, json={"user_id": ann}))


def test_the_handoff_goes_only_to_whoever_speaks_next(client, make_user):
    owner, code, base = room(client, make_user)
    ann, bo = make_user("Ann"), make_user("Bo")
    def ear(who):
        return client.get(f"{base}/handoff", params={"user_id": who})
    assert ear("").status_code in (400, 404)
    ok(say(client, base, ann))
    assert ear(ann).status_code == 409
    assert ok(ear(bo))["transcript"] == RIGHT
    solo_owner, _, solo = room(client, make_user, mode="individual")
    refused = client.get(f"{solo}/handoff", params={"user_id": bo})
    assert refused.status_code == 403
    ok(client.get(f"{solo}/handoff", params={"user_id": solo_owner}))
    seats_owner, _, seats = room(client, make_user, mode="seats")
    def heard(who):
        return client.get(f"{seats}/handoff", params={"user_id": who})
    assert heard(seats_owner).status_code == 409
    ok(client.post(f"{seats}/seats", json={"user_id": ann, "name": "Ann"}))
    assert heard(bo).status_code == 403
    ok(heard(ann))


def test_only_a_turn_that_touches_the_topic_earns_participation(client, make_user, db):
    _, _, base = room(client, make_user)
    idle, busy = make_user("Idle"), make_user("Busy")
    ok(say(client, base, idle, UNRELATED))
    ok(say(client, base, busy))

    async def earned(s):
        rows = await s.execute(select(XPEvent.user_id).where(XPEvent.user_id.in_([idle, busy])))
        return [r[0] for r in rows]

    assert db(earned) == [busy]


def test_typed_text_with_a_copyright_notice_is_refused_everywhere(client, make_user):
    owner = make_user("Lee", "educator")
    code = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "Heat"}))["code"]
    base = f"/api/sessions/{code}"
    def send(text):
        return client.post(f"{base}/reference", data={"user_id": owner, "text": text})
    assert "copyright notice" in send(NOTICE).json()["detail"]
    ok(send(RIGHT + " Licensed under Creative Commons CC-BY."))
    ok(client.put(f"{base}/key-points", json={"user_id": owner, "key_points": HEAT}))
    speaker = make_user("Ann")
    assert say(client, base, speaker, NOTICE).status_code == 422
    assert view(client, base, owner)["turns"] == []
    ok(say(client, base, speaker))
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    assert client.post(f"{base}/repairs", data={"user_id": speaker, "text": NOTICE}).status_code == 422
    notes = ("A heat pump moves existing heat from outdoors to indoors. "
             "The compressor uses electricity to move that heat. " + NOTICE)
    assert client.post("/api/lecture", json={"user_id": owner, "notes": notes}).status_code == 422


def test_recordings_obey_the_same_limits_and_leave_nothing_behind(client, make_user):
    owner = make_user("Lee", "educator")
    made = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "Heat"}))
    base = f"/api/sessions/{made['code']}"

    def explain(text):
        return client.post(f"{base}/reference", data={"user_id": owner, "text": text, "consent": "true"},
                           files={"audio": ("a.webm", b"sound")})

    short = explain("ab")
    assert short.status_code == 400 and short.json()["detail"] == "Say at least 10 characters"
    assert explain(NOTICE).status_code == 422
    assert stored(made["id"]) == []


def test_a_new_reference_replaces_the_recording_and_tells_the_room(client, make_user):
    owner = make_user("Lee", "educator")
    made = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "Heat"}))
    base = f"/api/sessions/{made['code']}"
    def send(name):
        return ok(client.post(f"{base}/reference", data={"user_id": owner, "text": RIGHT, "consent": "true"},
                                           files={"audio": (name, b"sound")}))
    first = send("a.webm")
    with client.websocket_connect(f"/ws/sessions/{made['code']}") as ws:
        for _ in range(100):
            if made["code"] in realtime.hub.sockets:
                break
            time.sleep(0.01)
        second = send("b.webm")
        assert ws.receive_json()["event"] == "session_updated"
    assert second["reference_audio_url"] != first["reference_audio_url"]
    assert stored(made["id"]) == [second["reference_audio_url"].rsplit("/", 1)[1]]
    assert client.get(first["reference_audio_url"]).status_code == 404


def test_replay_is_narrated_once_until_something_changes(client, make_user, monkeypatch, db, setting):
    owner, code, base = room(client, make_user)
    ok(say(client, base, make_user("Ann"), "A heat pump creates heat."))
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    spoken = []

    async def synthesize(text):
        spoken.append(text)
        return b"mp3"

    monkeypatch.setattr(voice, "synthesize", synthesize)
    session = view(client, base, owner)
    def play():
        return ok(client.post(f"{base}/replay", json={"user_id": owner}))
    first = play()
    count = len(spoken)
    assert count and first["voiced"] and play() == first and len(spoken) == count
    files = stored(session["id"])
    assert len(files) == count
    setting(elevenlabs_api_key="key")
    second = play()
    assert len(spoken) == 2 * count and second["items"] != first["items"]
    assert len(stored(session["id"])) == count and not set(files) & set(stored(session["id"]))

    async def silent(text):
        return None

    monkeypatch.setattr(voice, "synthesize", silent)
    setting(elevenlabs_api_key="")
    assert play()["voiced"] is False
    setting(elevenlabs_api_key="key")
    play()
    doc = db(lambda s: s.get(GameDoc, sessions.replay_id(session["id"])))
    assert doc.data["session"] == session["id"]
    ok(client.delete(base, params={"user_id": owner}))
    assert db(lambda s: s.get(GameDoc, sessions.replay_id(session["id"]))) is None and stored(session["id"]) == []


def test_a_group_board_needs_two_people(client, make_user, db):
    _, code, base = room(client, make_user, visibility="public")
    ok(say(client, base, make_user("Ann")))
    def ranked():
        return [r for r in ok(client.get("/api/leaderboard", params={"scope": "group"}))
                          if r["session_code"] == code]
    assert ranked() == []
    ok(say(client, base, make_user("Bo")))
    assert [r["members"] for r in ranked()] == [2]


def signed(client, name, **claims):
    headers = {"Authorization": f"Bearer {name}"}
    return ok(client.post("/api/me", headers=headers))["id"], headers


@pytest.fixture
def auth0(setting, monkeypatch):
    setting(auth0_domain="t.auth0.test", auth0_audience="api")

    def verify(token):
        if token == "bad":
            raise auth.AuthError("bad")
        name, _, email = token.partition(":")
        claims = {"sub": f"auth0|{name}", "name": name}
        if email:
            claims.update(email=email.lstrip("?"), email_verified=not email.startswith("?"))
        return claims

    monkeypatch.setattr(auth, "verify_token", verify)
    return setting


def test_recordings_need_a_right_to_the_room(client, auth0, db):
    owner, own = signed(client, "media-owner")
    ann, ann_head = signed(client, "media-ann")
    bo, bo_head = signed(client, "media-bo")
    _, out_head = signed(client, "media-out")
    made = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "Heat", "max_turns": 3}, headers=own))
    base = f"/api/sessions/{made['code']}"
    ref = ok(client.post(f"{base}/reference", data={"user_id": owner, "text": RIGHT, "consent": "true"},
                         files={"audio": ("r.webm", b"sound")}, headers=own))["reference_audio_url"]
    def hear(url, head):
        return client.get(url, headers=head).status_code
    assert hear(ref, own) == 200 and hear(ref, out_head) == 403
    ok(client.put(f"{base}/key-points", json={"user_id": owner, "key_points": HEAT}, headers=own))
    assert hear(ref, ann_head) == 200
    first = ok(client.post(f"{base}/turns", data={"user_id": ann, "turn_index": 0, "text": RIGHT, "consent": "true"},
                           files={"audio": ("a.webm", b"sound")}, headers=ann_head))["audio_url"]
    assert hear(first, ann_head) == 200 and hear(first, bo_head) == 200
    assert hear(ref, bo_head) == 403
    second = ok(client.post(f"{base}/turns", data={"user_id": bo, "turn_index": 1, "text": RIGHT}, headers=bo_head))
    assert second["audio_url"] is None
    assert hear(first, out_head) == 403
    ok(client.post(f"{base}/finish", json={"user_id": owner}, headers=own))
    assert hear(first, bo_head) == 200 and hear(first, out_head) == 403

    mine = storage.save_audio("interview-media1", b"x", "i.webm")

    async def seed(s):
        s.add(Interview(id="media1", user_id=ann, mode="technical", topic="T"))

    db(seed)
    assert hear(storage.media_url(mine), ann_head) == 200
    assert hear(storage.media_url(mine), bo_head) == 403
    assert hear(storage.media_url(storage.save_audio("interview-gone", b"x", "i.webm")), ann_head) == 403
    assert hear(storage.media_url(storage.save_audio("nowhere", b"x", "i.webm")), ann_head) == 403


def test_the_next_speaker_hears_only_while_it_is_their_turn(client, auth0):
    owner, own = signed(client, "seat-owner")
    ann, ann_head = signed(client, "seat-ann")
    made = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "Heat", "max_turns": 2,
                                                 "mode": "individual"}, headers=own))
    base = f"/api/sessions/{made['code']}"
    ref = ok(client.post(f"{base}/reference", data={"user_id": owner, "text": RIGHT, "consent": "true"},
                         files={"audio": ("r.webm", b"sound")}, headers=own))["reference_audio_url"]
    ok(client.put(f"{base}/key-points", json={"user_id": owner, "key_points": HEAT}, headers=own))
    assert client.get(ref, headers=ann_head).status_code == 403


def test_agents_cannot_fetch_offline_recordings(client, make_user):
    owner = make_user("Lee", "educator")
    made = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "Heat", "offline": True}))
    url = storage.media_url(storage.save_audio(made["id"], b"x", "r.webm"))
    assert client.get(url).status_code == 200
    assert client.get(url, headers=AGENT).status_code == 403


def refused(client, code, token=None, headers=None):
    with client.websocket_connect(f"/ws/sessions/{code}", headers=headers or {}) as ws:
        if token is not None:
            ws.send_text(token)
        assert ws.receive_json()["data"]["message"] == "Sign in required"
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 1008


def admitted(client, code, token=None, headers=None):
    with client.websocket_connect(f"/ws/sessions/{code}", headers=headers or {}) as ws:
        if token is not None:
            ws.send_text(token)
        for _ in range(200):
            if code in realtime.hub.sockets:
                break
            time.sleep(0.01)
        assert code in realtime.hub.sockets
    for _ in range(200):
        if code not in realtime.hub.sockets:
            break
        time.sleep(0.01)
    assert code not in realtime.hub.sockets


def test_live_updates_need_a_sign_in(client, auth0, monkeypatch):
    owner, own = signed(client, "ws-owner")
    code = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "Heat"}, headers=own))["code"]
    admitted(client, code, '{"token": "ws-owner"}')
    for message in ("hello", "{}", "[1]", '{"token": "bad"}'):
        refused(client, code, message)
    monkeypatch.setattr(socketauth, "TOKEN_WAIT", 0.05)
    refused(client, code)
    auth0(auth0_allowed_emails=frozenset({"a@b.test"}))
    refused(client, code, '{"token": "ws-owner"}')
    admitted(client, code, '{"token": "ws-owner:a@b.test"}')


def test_live_updates_accept_the_browser_cookie_from_the_app_only(client, setting):
    owner = ok(client.post("/api/users", json={"name": "Lee", "role": "educator"}))["id"]
    code = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "Heat"}))["code"]
    setting(auth0_domain="t.auth0.test", auth0_client_id="cid", auth0_client_secret="sec",
            base_url="http://localhost:5173")
    cookie = websession._sign({"kind": "session", "sid": "s", "sub": "auth0|c", "exp": int(time.time()) + 60,
                               "email": "a@b.test", "email_verified": True})
    jar = {"cookie": f"{websession.COOKIE}={cookie}"}
    admitted(client, code, headers=jar)
    admitted(client, code, headers={**jar, "origin": "http://localhost:5173"})
    refused(client, code, headers={**jar, "origin": "https://evil.test"})
    setting(auth0_allowed_emails=frozenset({"someone@x.test"}))
    refused(client, code, headers=jar)


def test_a_client_that_leaves_before_signing_in_is_dropped(run, setting):
    class Gone:
        cookies, headers = {}, {}

        async def receive_text(self):
            raise WebSocketDisconnect(1001)

    assert run(socketauth.signed_in, Gone()) is False


def test_lecturer_accounts_can_be_limited_to_listed_addresses(client, auth0):
    def ask(token, **body):
        return client.post("/api/me", json=body, headers={"Authorization": f"Bearer {token}"})
    assert ok(ask("open-teacher", role="educator"))["role"] == "educator"
    auth0(auth0_lecturer_emails=frozenset({"prof@uni.test"}))
    for token in ("fresh-student", "fresh-other:x@uni.test", "fresh-unproven:?prof@uni.test"):
        assert ask(token, role="educator").status_code == 403
        assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 404
    assert ok(ask("fresh-student"))["role"] == "student"
    assert ask("fresh-student", role="educator").status_code == 403
    assert ok(ask("fresh-prof:prof@uni.test", role="educator"))["role"] == "educator"
    assert ok(ask("open-teacher", role="educator"))["role"] == "educator"
    assert ok(ask("open-teacher", role="student"))["role"] == "student"


class Broken:
    def __call__(self):
        raise OSError("disk full")


def test_without_consent_rules_a_failed_log_only_warns(run, monkeypatch, caplog):
    monkeypatch.setattr(datalog, "SessionLocal", Broken())
    run(datalog.record, "gemini", "call", 1)
    assert "Could not write the data log" in caplog.text


def test_with_consent_rules_nothing_is_sent_unless_it_can_be_logged(client, make_user, run, monkeypatch, setting,
                                                                   consent, web):
    owner, code, base = room(client, make_user)
    session = view(client, base, owner)
    setting(require_cloud_consent=True, elevenlabs_api_key="key", elevenlabs_facilitator_agent_id="agent",
            gemini_api_key="g", cohere_api_key="c", youtube_api_key="y")
    consent(session["id"], ["elevenlabs", "gemini"])
    consent("general", ["gemini", "elevenlabs", "cohere", "youtube"])
    monkeypatch.setattr(datalog, "SessionLocal", Broken())
    with pytest.raises(datalog.DataLogUnavailable):
        run(datalog.record, "gemini", "call", 1)
    assert run(voice.synthesize, "hello") is None
    assert run(llm.embed, ["a"]) is None
    assert run(llm.structured, "analysis", "s", "p", ReplayLine) == (None, None)
    assert all("youtube.com/results" in v["url"] for v in run(tutor.search_youtube, "heat"))
    reply = client.post(f"{base}/facilitator", json={"user_id": owner})
    assert reply.status_code == 503 and "nothing was sent" in reply.json()["detail"]
    spoken = ok(speak(client, base, make_user("Ann")))
    assert spoken["transcript"] == RIGHT
    mute = client.post(f"{base}/turns", data={"user_id": make_user("Bo"), "turn_index": 1, "consent": "true"},
                       files={"audio": ("a.webm", b"sound")})
    assert mute.status_code == 503 and len(stored(session["id"])) == 1
    assert web.calls == []


def test_an_upload_search_stops_when_it_cannot_be_logged(client, make_user, setting, monkeypatch):
    from app.wc import uploadscan

    uid = make_user("Scan")
    fetched = []
    monkeypatch.setattr(uploadscan.cloud, "http", lambda *a, **k: fetched.append(a) or (200, {}, b"{}"))
    text = b"Tides come from the pull of the moon on the oceans while the sun adds a smaller pull of its own. " * 4
    def send():
        return client.post("/api/scan", data={"user_id": uid, "web_consent": "true"},
                                   files={"file": ("t.txt", text)})
    ok(send())
    assert fetched
    assert [e["service"] for e in ok(client.get("/api/data-log", params={"user_id": uid}))][-1] == "web-search"
    fetched.clear()
    setting(require_cloud_consent=True)
    monkeypatch.setattr(datalog, "SessionLocal", Broken())
    reply = send()
    assert reply.status_code == 503 and fetched == []


def test_repair_xp_is_reserved_in_a_fixed_order(client, make_user, monkeypatch):
    owner, code, base = room(client, make_user, max_turns=2)
    ann, bo = make_user("Ann"), make_user("Bo")
    ok(say(client, base, ann))
    ok(say(client, base, bo))
    held = []
    real = xp.reserve

    async def watch(db, users):
        held.append(list(users))
        await real(db, users)

    monkeypatch.setattr(xp, "reserve", watch)
    ok(client.post(f"{base}/repairs", data={"user_id": owner, "text": RIGHT}))
    assert held[0] == sorted(held[0]) and {ann, bo, owner} <= set(held[0])


def test_postgres_takes_one_lock_per_person(run):
    taken = []

    class Postgres:
        def get_bind(self):
            return type("Bind", (), {"dialect": type("Dialect", (), {"name": "postgresql"})()})()

        async def execute(self, statement, values):
            taken.append((str(statement), values["user_id"]))

    run(xp.reserve, Postgres(), ["a", "b"])
    assert [u for _, u in taken] == ["a", "b"] and all("pg_advisory_xact_lock" in s for s, _ in taken)


def test_gaps_wait_until_the_room_is_finished(client, make_user, db):
    owner, code, base = room(client, make_user)
    ann = make_user("Ann")
    ok(say(client, base, ann, "A heat pump creates heat."))
    assert ok(client.get(f"/api/users/{ann}/gaps")) == []
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    assert ok(client.get(f"/api/users/{ann}/gaps"))


def test_a_slow_listener_is_dropped_without_holding_the_others(run, monkeypatch):
    monkeypatch.setattr(realtime, "SEND_TIMEOUT", 0.05)
    heard = []

    class Socket:
        def __init__(self, wait):
            self.wait = wait

        async def send_json(self, message):
            await asyncio.sleep(self.wait)
            heard.append(message["event"])

    hub = Hub()
    slow, fast = Socket(30), Socket(0)
    hub.connect("A", slow)
    hub.connect("A", fast)
    started = time.monotonic()
    run(hub.broadcast, "A", "ping", {})
    assert time.monotonic() - started < 5 and heard == ["ping"] and hub.sockets["A"] == {fast}
    hub.disconnect("A", fast)
    hub.disconnect("A", fast)
    run(hub.broadcast, "A", "ping", {})
    assert hub.sockets == {}


def test_locks_are_forgotten_once_nobody_holds_them():
    locks = WeakValueDictionary()
    held = named_lock(locks, "A")
    assert named_lock(locks, "A") is held and len(locks) == 1
    del held
    assert len(locks) == 0


def test_unknown_codes_leave_no_locks_behind(client, make_user):
    uid = make_user("Ann")
    for i in range(20):
        assert client.post(f"/api/sessions/NONE{i}/finish", json={"user_id": uid}).status_code == 404
    assert not [k for k in realtime.hub.locks.keys() if k.startswith("NONE")]
