import asyncio

import httpx
import pytest
from sqlalchemy import func, select

from app import datalog
from app.db import ChainSession, ConfidenceRecord, ConsentRecord, XPEvent
from app.main import app
from app.services import detective, knowledge_dna
from app.routers.games import todays_case

from .conftest import ok
from .test_games import HEAT, RIGHT

AGENT = {"x-whisper-client": "agent"}
OUTSIDE = "Only the lecturer and the people in this chain can do this"


def open_room(client, owner, **extra):
    code = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "Heat", "max_turns": 4, **extra}))["code"]
    base = f"/api/sessions/{code}"
    ok(client.post(f"{base}/reference", data={"user_id": owner, "text": RIGHT}))
    ok(client.put(f"{base}/key-points", json={"user_id": owner, "key_points": HEAT}))
    return code, base


def say(client, base, user, text=RIGHT):
    state = ok(client.get(base, params={"user_id": user}))
    return client.post(f"{base}/turns", data={"user_id": user, "turn_index": len(state["turns"]), "text": text})


def earned(db, user):
    async def read(s):
        return sorted(await s.scalars(select(XPEvent.kind).where(XPEvent.user_id == user)))

    return db(read)


@pytest.fixture
def together(run):
    def go(*requests):
        async def send():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
                async def one(request):
                    delay, method, url, kwargs = request
                    await asyncio.sleep(delay)
                    return await c.request(method, url, **kwargs)

                return await asyncio.gather(*[one(r) for r in requests])

        return run(send)

    return go


def slowed(monkeypatch, module, name, seconds=0.2):
    real = getattr(module, name)

    async def slow(*args, **kwargs):
        await asyncio.sleep(seconds)
        return await real(*args, **kwargs)

    monkeypatch.setattr(module, name, slow)


def test_outsiders_cannot_add_ai_turns(client, make_user):
    owner, speaker, outsider = make_user("Lee", "educator"), make_user("Ann"), make_user("Eve")
    code, base = open_room(client, owner)
    def add(user):
        return client.post(f"{base}/ai-turns", json={"user_id": user})
    refused = add(outsider)
    assert refused.status_code == 403 and refused.json()["detail"] == OUTSIDE
    seen = ok(client.get(base, params={"user_id": outsider}))
    assert seen["turns"] == [] and seen["is_member"] is False
    assert ok(client.get(base))["is_member"] is False
    ok(add(owner))
    ok(say(client, base, speaker))
    assert ok(client.get(base, params={"user_id": speaker}))["is_member"]
    ok(add(speaker))


def test_a_seat_makes_you_part_of_the_room(client, make_user):
    owner, seated, outsider = make_user("Lee", "educator"), make_user("Bo"), make_user("Eve")
    code, base = open_room(client, owner, mode="seats")
    assert client.post(f"{base}/ai-turns", json={"user_id": seated}).status_code == 403
    ok(client.post(f"{base}/seats", json={"user_id": owner, "name": "Ana"}))
    ok(client.post(f"{base}/seats", json={"user_id": seated, "name": "Bo"}))
    assert ok(client.get(base, params={"user_id": seated}))["is_member"]
    ok(say(client, base, owner))
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    def repair(user):
        return client.post(f"{base}/repairs", data={"user_id": user, "text": RIGHT})
    assert repair(outsider).status_code == 403
    ok(repair(seated))


def test_outsiders_cannot_repair_replay_or_open_someone_elses_tutor(client, make_user, db, tmp_path):
    owner, speaker, outsider = make_user("Lee", "educator"), make_user("Ann"), make_user("Eve")
    code, base = open_room(client, owner)
    turn = ok(say(client, base, speaker))
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    wav = {"audio": ("a.wav", b"RIFF0000WAVE", "audio/wav")}
    for kind in ("group_repair", "reverse_whisper"):
        refused = client.post(f"{base}/repairs", data={"user_id": outsider, "text": RIGHT, "kind": kind})
        assert refused.status_code == 403 and refused.json()["detail"] == OUTSIDE
    assert client.post(f"{base}/repairs", data={"user_id": outsider, "consent": "true"}, files=wav).status_code == 403
    assert client.post(f"{base}/replay", json={"user_id": outsider}).status_code == 403
    assert client.post(f"{base}/turns/{turn['id']}/tutor", json={"user_id": outsider}).status_code == 403
    view = ok(client.get(base, params={"user_id": owner}))
    assert view["status"] == "repair" and view["repairs"] == []
    assert earned(db, outsider) == [] and earned(db, speaker) == ["chain_participation"]
    ok(client.post(f"{base}/turns/{turn['id']}/tutor", json={"user_id": speaker}))
    ok(client.post(f"{base}/turns/{turn['id']}/tutor", json={"user_id": owner}))


def test_only_the_owner_speaks_in_a_solo_room(client, make_user):
    owner, outsider = make_user("Solo"), make_user("Eve")
    code, base = open_room(client, owner, mode="individual")
    refused = say(client, base, outsider)
    assert refused.status_code == 403 and "solo study room" in refused.json()["detail"]
    ok(say(client, base, owner))
    ok(say(client, base, owner))


def test_one_person_alone_earns_no_group_reward(client, make_user, db):
    lone = make_user("Solo")
    code, base = open_room(client, lone, mode="individual", max_turns=2)
    ok(say(client, base, lone))
    ok(client.post(f"{base}/ai-turns", json={"user_id": lone}))
    done = ok(client.post(f"{base}/repairs", data={"user_id": lone, "text": RIGHT}))
    assert done["session_status"] == "complete"
    assert [e["kind"] for e in done["xp_awarded"]] == ["knowledge_repair"]
    assert "group_challenge" not in earned(db, lone)


def test_a_shared_screen_still_counts_as_a_group(client, make_user, db):
    owner = make_user("Lee", "educator")
    code, base = open_room(client, owner, mode="seats", max_turns=2)
    for name in ("Ana", "Bo"):
        ok(client.post(f"{base}/seats", json={"user_id": owner, "name": name}))
    ok(say(client, base, owner))
    ok(say(client, base, owner))
    ok(client.post(f"{base}/repairs", data={"user_id": owner, "text": RIGHT}))
    assert "group_challenge" in earned(db, owner)


def test_agents_never_see_offline_rooms_in_lists(client, make_user):
    owner, speaker = make_user("Lee", "educator"), make_user("Ann")
    code, base = open_room(client, owner, offline=True, visibility="public")
    ok(say(client, base, speaker))
    ok(say(client, base, make_user("Bo")))
    def listed(**kw):
        return [s["code"] for s in ok(client.get("/api/sessions", **kw))]
    def ranked(**kw):
        return [s["session_code"] for s in ok(client.get("/api/leaderboard?scope=group&days=1", **kw))]
    assert code in listed() and code not in listed(headers=AGENT)
    everyone = ranked()
    assert code not in ranked(headers=AGENT)
    assert code in everyone or len(everyone) == 20


def test_deleting_a_room_forgets_who_consented(client, make_user, db):
    owner = make_user("Lee", "educator")
    code, base = open_room(client, owner)
    ok(client.put(f"{base}/consent", json={"user_id": owner, "names": ["Ana"], "providers": ["gemini"]}))
    room_id = ok(client.get(base, params={"user_id": owner}))["id"]
    assert room_id in datalog._consent
    ok(client.delete(base, params={"user_id": owner}))
    assert db(lambda s: s.get(ConsentRecord, room_id)) is None and room_id not in datalog._consent


def test_finishing_waits_for_the_turn_being_marked(client, make_user, together, monkeypatch, db):
    owner, speaker, late = make_user("Lee", "educator"), make_user("Ann"), make_user("Bo")
    code, base = open_room(client, owner)
    ok(say(client, base, speaker))
    slowed(monkeypatch, knowledge_dna, "analyse_text")
    turn, finish = together(
        (0, "POST", f"{base}/turns", {"data": {"user_id": late, "turn_index": 1, "text": RIGHT}}),
        (0.05, "POST", f"{base}/finish", {"json": {"user_id": owner}}))
    assert turn.status_code == 200 and finish.status_code == 200
    assert len(finish.json()["turns"]) == 2


def test_repairs_arriving_together_complete_the_room_once(client, make_user, together, monkeypatch, db):
    owner, speaker, second = make_user("Lee", "educator"), make_user("Ann"), make_user("Bo")
    code, base = open_room(client, owner)
    ok(say(client, base, speaker))
    ok(say(client, base, second))
    ok(client.post(f"{base}/finish", json={"user_id": owner}))
    slowed(monkeypatch, knowledge_dna, "analyse_text", 0.05)
    request = (0, "POST", f"{base}/repairs", {"data": {"user_id": speaker, "text": RIGHT}})
    replies = together(*[request] * 5)
    assert [r.status_code for r in replies] == [200] * 5
    assert sum(bool(r.json()["xp_awarded"]) for r in replies) == 1
    assert earned(db, speaker) == ["chain_participation", "group_challenge", "knowledge_repair"]


def test_interview_answers_arriving_together_stay_in_order(client, make_user, together, db):
    uid = make_user("Iv")
    iv = ok(client.post("/api/interviews", json={"user_id": uid, "topic": "Heat"}))["id"]
    answer = (0, "POST", f"/api/interviews/{iv}/answer", {"data": {"user_id": uid, "text": RIGHT}})
    assert [r.status_code for r in together(*[answer] * 4)] == [200] * 4
    end = (0, "POST", f"/api/interviews/{iv}/end", {"json": {"user_id": uid}})
    ended = together(*[end] * 4)
    assert [r.status_code for r in ended] == [200] * 4
    assert [t["index"] for t in ended[-1].json()["turns"]] == [0, 1, 2, 3]
    assert earned(db, uid).count("mock_interview") == 1


def test_a_detective_case_is_answered_once(client, make_user, together, monkeypatch, db):
    uid = make_user("Det")
    case = ok(client.post("/api/challenges/detective", json={"user_id": uid, "topic": "Heat", "fact": "Heat moves"}))
    slowed(monkeypatch, detective, "judge", 0.05)
    answer = (0, "POST", f"/api/challenges/{case['id']}/answer",
              {"json": {"user_id": uid, "answer": "It is wrong, heat moves.", "confidence": 50}})
    assert sorted(r.status_code for r in together(*[answer] * 4)) == [200, 409, 409, 409]

    async def rows(s):
        return await s.scalar(select(func.count()).select_from(ConfidenceRecord).where(ConfidenceRecord.user_id == uid))

    assert db(rows) == 1


def test_the_daily_challenge_counts_confidence_once(client, make_user, together, monkeypatch, db):
    uid = make_user("Day")
    case, _ = todays_case()
    text = " ".join(line.split("|")[0] for line in case["points"].split("\n"))
    slowed(monkeypatch, knowledge_dna, "analyse_text", 0.05)
    answer = (0, "POST", "/api/daily/answer", {"json": {"user_id": uid, "text": text, "confidence": 60}})
    assert [r.status_code for r in together(*[answer] * 4)] == [200] * 4

    async def rows(s):
        return await s.scalar(select(func.count()).select_from(ConfidenceRecord).where(ConfidenceRecord.user_id == uid))

    assert db(rows) == 1


def test_a_blank_user_id_means_the_signed_in_user(client, setting, monkeypatch, db):
    from app import auth

    setting(auth0_domain="t.auth0.test", auth0_audience="api")
    monkeypatch.setattr(auth, "verify_token", lambda token: {"sub": f"auth0|{token}", "name": token})
    headers = {"Authorization": "Bearer blank-owner"}
    me = ok(client.post("/api/me", headers=headers))["id"]
    made = ok(client.post("/api/sessions", json={"owner_id": "", "topic": "Mine"}, headers=headers))
    assert made["owner_id"] == me and made["is_owner"] and made["is_member"]
    case = ok(client.post("/api/challenges/detective", json={"user_id": "", "fact": "Heat moves"}, headers=headers))
    ok(client.post(f"/api/challenges/{case['id']}/answer", json={"user_id": "", "answer": "No"}, headers=headers))
    iv = ok(client.post("/api/interviews", json={"user_id": "", "topic": "Heat"}, headers=headers))
    ok(client.post(f"/api/interviews/{iv['id']}/end", json={"user_id": me}, headers=headers))


def test_no_chain_session_is_left_without_an_owner(db):
    async def orphans(s):
        return await s.scalar(select(func.count()).select_from(ChainSession).where(ChainSession.owner_id == ""))

    assert db(orphans) == 0
