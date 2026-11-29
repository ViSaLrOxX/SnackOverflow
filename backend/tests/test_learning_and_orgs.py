from app.ai import llm, schemas
from sqlalchemy import select

from app.db import ChainSession, Turn
from app.routers import sessions
from app.services import guided, heuristics, voice, xp
from app.wc import drift

from .conftest import ok
from .test_games import WRONG, ai, chain

AGENT = {"x-whisper-client": "agent"}


def test_practice_sources(client, make_user, db, setting, monkeypatch):
    uid, other = make_user("Prac"), make_user("Else")
    new = lambda **body: client.post("/api/practice", json={"user_id": uid, "mode": "tutor", **body})
    assert new(bank_id="nope").status_code == 404
    assert new().status_code == 400
    assert new(topic="Anything", fact=" | wrong: x").status_code == 400

    ai(monkeypatch, guided, replies={schemas.SocraticPlan: {"question": " Q? ", "key_points": [" a ", ""]}})
    assert ok(new(topic="Something new"))["question"] == "Q?"
    monkeypatch.undo()

    owner = make_user("Lee", "educator")
    code = chain(client, owner)
    turn = ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": uid, "text": WRONG}))
    assert new(session_code=code, turn_id="nope").status_code == 404
    assert client.post("/api/practice", json={"user_id": other, "mode": "tutor", "session_code": code,
                                              "turn_id": turn["id"]}).status_code == 403
    assert new(session_code=code, turn_id=turn["id"]).status_code == 403
    ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": owner}))
    assert ok(new(session_code=code, turn_id=turn["id"]))["consent_scope"] == "room"
    empty = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "E"}))["code"]

    async def add_turn(s):
        room = await s.scalar(select(ChainSession).where(ChainSession.code == empty))
        room.status = "repair"
        s.add(Turn(id="bare-turn", session_id=room.id, idx=0, user_id=uid, display_name="P", input_mode="text",
                   transcript="x"))

    db(add_turn)
    assert new(session_code=empty, turn_id="bare-turn").status_code == 409


def test_practice_conversation_limits(client, make_user, setting, web, monkeypatch, db):
    uid = make_user("Limit")
    tutor = ok(client.post("/api/practice", json={"user_id": uid, "mode": "tutor", "topic": "Light",
                                                  "fact": "Plants absorb light"}))
    url = f"/api/practice/{tutor['id']}"
    said = {"user_id": uid, "text": "no idea"}
    assert client.post(f"{url}/reveal", json={"user_id": uid}).status_code == 409
    monkeypatch.setattr(guided, "MAX_ATTEMPTS", 3)
    for _ in range(3):
        ok(client.post(f"{url}/reply", json=said))
    assert client.post(f"{url}/reply", json=said).status_code == 409
    voice_url, body = f"{url}/voice", {"user_id": uid}
    assert client.post(voice_url, json=body).status_code == 503
    setting(offline_only=True)
    assert client.post(voice_url, json=body).status_code == 503
    setting(offline_only=False, elevenlabs_api_key="e", elevenlabs_socratic_agent_id="agent")
    web.on("get-signed-url", body={"signed_url": "wss://x"})
    assert ok(client.post(voice_url, json=body))["signed_url"] == "wss://x"
    web.on("get-signed-url", body={})
    assert client.post(voice_url, json=body).status_code == 502
    web.on("get-signed-url", status=500, body={})
    assert client.post(voice_url, json=body).status_code == 502

    async def unavailable(*_):
        raise voice.VoiceUnavailable("not now")

    monkeypatch.setattr(voice, "signed_url", unavailable)
    assert client.post(voice_url, json=body).status_code == 503
    setting(require_cloud_consent=True)
    assert client.post(voice_url, json=body).status_code == 403
    setting(require_cloud_consent=False)
    ok(client.post(f"{url}/reveal", json=body))
    assert client.post(f"{url}/reveal", json=body).status_code == 409
    assert client.post(voice_url, json=body).status_code == 409
    assert client.post(f"{url}/reply", json=said).status_code == 409
    local = ok(client.post("/api/practice", json={"user_id": uid, "mode": "tutor", "topic": "Light",
                                                  "fact": "Plants absorb light", "offline": True}))
    assert client.post(f"/api/practice/{local['id']}/voice", json=body).status_code == 409
    assert client.get(f"/api/practice/{local['id']}", params={"user_id": uid}, headers=AGENT).status_code == 403
    assert client.get(f"/api/practice/{local['id']}", params={"user_id": make_user("N")}).status_code == 404


def test_guided_tutor_rules():
    assert guided._keyword("Light", "light") == ""
    assert len(guided._hints({"text": "Light"}, "light", "q")) == 2
    assert len(guided._hints({"text": "Chlorophyll absorbs"}, "light", "q")) == 3
    points = [{"text": "Plants absorb light", "wrong": ["emit light"]}]
    reply, state = guided.guided_turn("Light", "q", points, {}, "They emit light")
    assert "emit light" in reply and state["probe"] == 0
    reply, _ = guided.guided_turn("Light", "q", points, state, "They emit light")
    assert reply.startswith("Let's test that from another side.")
    banked = [{"text": "Zebra", "accept": [r"stripes"]}]
    assert guided.gives_away("It has stripes. Why?", banked)
    assert not guided.gives_away("Why stripes?", banked)


def test_offline_judging_edges():
    assert ("transfer", "create") in heuristics.flips("It moves heat, not creating it", "It creates heat")
    assert heuristics.flips("two or three", "three or four") == [("two", "four")]
    judge = heuristics.judge_key_point
    judge("It transfers heat and creates movement", "It moves heat, not creating movement")
    judge("It transfers heat and creates movement", "It moves heat. It is not creating movement", reference="not creating")
    assert heuristics._new_negations("Pumps create movement", "never creating movement", "It is not creating movement") == []
    assert heuristics._ruled_out("heat moves", "x", set()) is None
    heuristics._ruled_out("It is not it", "heat", {"heat"})
    heuristics._ruled_out("Heat is not made", "Heat is made here", set())
    assert heuristics._denied_claim("it is the", "not now", "") is None
    assert heuristics.plant_error("The cold side")[0] == "The warm side"
    assert heuristics.plant_error("increasing speed")[0].startswith("decreasing")
    assert heuristics.plant_error("It moved")[0] == "It created"
    assert heuristics.plant_error("We move")[0] == "We create"
    assert drift.pick_sentences("It is the one that it is. Heat moves from cold to warm places. "
                                "The compressor does the main work.", 2) == [
        "Heat moves from cold to warm places.", "The compressor does the main work."]
    assert llm._unfence("```\n{}\n```") == "{}"


def test_small_leftovers(db, make_user):
    uid = make_user("Xp")

    async def award(s):
        return await xp.award(s, uid, "knowledge_repair")

    assert len(db(award)) == 1


def test_tutor_privacy_and_offline_guide_answer(client, make_user):
    owner, speaker, outsider = make_user("Own", "educator"), make_user("Spk"), make_user("Out")
    code = chain(client, owner)
    turn = ok(client.post(f"/api/sessions/{code}/turns", data={"user_id": speaker, "text": WRONG}))
    url = f"/api/sessions/{code}/turns/{turn['id']}/tutor"
    assert client.post(url, json={"user_id": outsider}).status_code == 403
    assert client.post(url, json={"user_id": speaker}).status_code == 403
    ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": owner}))
    ok(client.post(url, json={"user_id": speaker}))
    answer = sessions.offline_answer({"first_change": {"turn_index": 0, "status": "omitted", "quote": "", "note": ""}})
    assert answer.startswith("The first change is at turn 1, marked omitted. This is an automated reading")


def test_lecture_notes_skip_sentences_without_content():
    chosen = drift.pick_sentences("It is as it is and so it is. Heat moves from cold to warm places. "
                                  "The compressor does the main work.", 3)
    assert chosen == ["Heat moves from cold to warm places.", "The compressor does the main work."]
