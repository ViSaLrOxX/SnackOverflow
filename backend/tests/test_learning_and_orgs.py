import hashlib
import hmac
import json
import time

import pytest

from app.ai import llm, schemas
from sqlalchemy import select

from app.db import CalibrationAnswer, ChainSession, ConfidenceRecord, GameDoc, Organisation, Turn, new_id
from app.routers import modules, orgs, sessions, socratic as socratic_router
from app.services import billing, guided, heuristics, insight, insights, socratic, voice, xp
from app.wc import calibration_bank as bank
from app.wc import drift
from app.wc.socratic_lessons import LESSONS

from .conftest import ok
from .test_games import HEAT, RIGHT, WRONG, ai, chain

AGENT = {"x-whisper-client": "agent"}


def test_quiz_errors(client, make_user, monkeypatch):
    uid = make_user("Quiz")
    assert ok(client.get("/api/calibration/topics"))["topics"] == bank.TOPICS
    assert client.get("/api/calibration/questions", params={"user_id": uid, "topic": "Nope"}).status_code == 404
    body = {"user_id": uid, "question_id": "nope", "choice": 0, "confidence": 50}
    assert client.post("/api/calibration/answer", json=body).status_code == 404
    short = {**bank.QUESTIONS[0], "id": "short", "choices": ["a", "b"]}
    monkeypatch.setitem(bank.BY_ID, "short", short)
    assert client.post("/api/calibration/answer", json={**body, "question_id": "short", "choice": 3}).status_code == 422


def test_scripted_lesson_edges(client, make_user, setting, web, monkeypatch):
    uid = make_user("Lesson")
    lesson = next(iter(LESSONS))
    talk = ok(client.post("/api/socratic", json={"user_id": uid, "lesson": lesson}))
    nudge = ok(client.post(f"/api/socratic/{talk['id']}/reply", json={"user_id": uid, "message": "  "}))
    assert nudge["messages"][-1]["text"].startswith("Take a guess")
    speak = {"user_id": uid, "text": "hello"}
    assert client.post("/api/socratic/speak", json=speak).status_code == 204
    setting(elevenlabs_api_key="e")
    web.on("text-to-speech", content=b"mp3")
    assert client.post("/api/socratic/speak", json=speak).content == b"mp3"

    class Ghost:
        pass

    async def load(db, talk_id, user_id):
        return Ghost()

    monkeypatch.setattr(socratic_router, "load", load)
    assert client.post("/api/socratic/gone/reply", json={"user_id": uid, "message": "x"}).status_code == 404


def test_lesson_voice_follows_user_consent(client, make_user, setting, web):
    uid = make_user("Voice")
    setting(elevenlabs_api_key="e", require_cloud_consent=True)
    web.on("text-to-speech", content=b"mp3")
    speak = {"user_id": uid, "text": "hello"}
    assert client.post("/api/socratic/speak", json=speak).status_code == 204
    assert not web.calls
    ok(client.put("/api/consent", json={"user_id": uid, "names": ["V"], "providers": ["elevenlabs"]}))
    assert client.post("/api/socratic/speak", json=speak).content == b"mp3"


def test_repeated_trap_moves_on():
    for lesson_id, lesson in LESSONS.items():
        for key, step in lesson["steps"].items():
            for trap in step.get("traps", []):
                if trap["goto"] != key:
                    continue
                phrase = trap["match"][0]
                text = phrase if isinstance(phrase, str) else " ".join(
                    part if isinstance(part, str) else part[0] for part in phrase)
                first = socratic.respond(lesson_id, key, 0, text)
                if first["tutor"] != trap["reply"]:
                    continue
                last = socratic.respond(lesson_id, key, socratic.MAX_ATTEMPTS - 1, text)
                assert last["tutor"] != trap["reply"]
                return
    pytest.fail("no repeating trap found")


def test_practice_sources(client, make_user, db, setting, monkeypatch):
    uid, other = make_user("Prac"), make_user("Else")
    def new(**body):
        return client.post("/api/practice", json={"user_id": uid, "mode": "tutor", **body})
    assert new(record_id="nope").status_code == 404
    assert new(bank_id="nope").status_code == 404
    assert new().status_code == 400
    assert new(topic="Anything", fact=" | wrong: x").status_code == 400

    async def seed(s):
        s.add(ConfidenceRecord(id="rec-offline", user_id=uid, topic="T", source="interview", question="Why?",
                               confidence=90, accuracy=0, offline=True))
        s.add(ConfidenceRecord(id="rec-plain", user_id=uid, topic="T", source="interview", question="Why?",
                               confidence=90, accuracy=0))

    db(seed)
    refused = client.post("/api/practice", json={"user_id": uid, "mode": "tutor", "record_id": "rec-offline"},
                          headers=AGENT)
    assert refused.status_code == 403
    assert new(record_id="rec-plain").status_code == 400
    ai(monkeypatch, guided, replies={schemas.SocraticPlan: {"question": " Q? ", "key_points": [" a ", ""]}})
    assert ok(new(record_id="rec-plain"))["question"] == "Why?"
    assert ok(new(topic="Something new"))["question"] == "Q?"
    monkeypatch.undo()

    owner = make_user("Lee", "educator")
    code = chain(client, owner)
    turn = ok(client.post(f"/api/sessions/{code}/turns", data={"turn_index": 0, "user_id": uid, "text": WRONG}))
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
    assert client.post(f"{url}/answer", json=said).status_code == 409
    check = ok(client.post("/api/practice", json={"user_id": uid, "mode": "check", "topic": "Light",
                                                  "fact": "Plants absorb light"}))
    assert client.post(f"/api/practice/{check['id']}/reply", json=said).status_code == 409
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


def test_advice_rules():
    sure = [{"topic": "T", "confidently_wrong": 50}]
    assert insights.recommend([], sure)["concept"] == "T"
    assert insights.recommend([], [{"topic": "T", "confidently_wrong": 1}]) is None
    assert insights.recommend([], []) is None
    lost = {"concept": "Entropy.", "misunderstood": 0, "incomplete": 40, "common_mistake": None}
    assert insights.recommend([lost])["text"].startswith("Give “Entropy” more time")

    class Item:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    seat = Item(is_ai=False, user_id=None, display_name="Ann", idx=0)
    assert insights.student_of(Item(owner_id="o", id="s", mode="group"), seat) == "name:ann"
    point = Item(id="k", text="Heat moves", wrong=None)
    turns = [Item(is_ai=False, user_id="u", display_name="U", idx=0, changes=[], transcript="x", translation=None)]
    room = Item(id="s", owner_id="o", mode="group", key_points=[point], turns=turns, repairs=[], topic="T",
                reference_text="r", offline=False, course=None, created_at=None, code="c")
    data = insights.collect([room])
    assert data.heard == []
    assert insights._materials(data, 5) == []


def test_example_and_offline_advice(client, make_user):
    teacher = make_user("Teach", "educator")
    made = ok(client.post("/api/insights/advice", json={"user_id": teacher, "example": True}))
    assert made["by"] == "rules" and "No AI provider" in made["note"]
    code = chain(client, teacher, offline=True, max_turns=8)
    for n in range(6):
        ok(client.post(f"/api/sessions/{code}/turns", data={"turn_index": n, "user_id": make_user(f"o{n}"), "text": RIGHT}))
    ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": teacher}))
    local = ok(client.post("/api/insights/advice", json={"user_id": teacher}))
    assert local["by"] == "rules" and "Offline rooms are never sent" in local["note"]


def test_module_limits(client, make_user, monkeypatch):
    teacher, student = make_user("Teach", "educator"), make_user("Stu")
    assert client.post("/api/modules", json={"user_id": teacher, "name": "   "}).status_code == 422
    monkeypatch.setattr(modules, "MAX_OWNED", 1)
    first = ok(client.post("/api/modules", json={"user_id": teacher, "name": "One"}))["teaching"][0]
    ok(client.post("/api/modules", json={"user_id": teacher, "name": "ONE"}))
    assert client.post("/api/modules", json={"user_id": teacher, "name": "Two"}).status_code == 409
    monkeypatch.setattr(modules, "MAX_OWNED", 5)
    second = ok(client.post("/api/modules", json={"user_id": teacher, "name": "Two"}))["teaching"][1]
    monkeypatch.setattr(modules, "MAX_JOINED", 1)
    def join(m):
        return client.post("/api/modules/join", json={"user_id": student, "code": m["join_code"], "agree": True})
    ok(join(first))
    ok(join(first))
    assert join(second).status_code == 409
    assert client.put("/api/modules/current", json={"user_id": student, "module_id": second["id"]}).status_code == 404
    off = ok(client.put("/api/modules/current", json={"user_id": student}))
    assert not off["joined"][0]["current"]
    assert ok(client.put("/api/modules/current", json={"user_id": student, "module_id": first["id"]}))["joined"][0]["current"]


def test_organisation_rules(client, make_user, monkeypatch, setting, web, db):
    admin, other, third = (make_user(n, "educator") for n in ("Admin", "Other", "Third"))
    assert client.post("/api/orgs", json={"user_id": admin, "name": "  "}).status_code == 422
    org = ok(client.post("/api/orgs", json={"user_id": admin, "name": "Uni"}))["org"]
    base = f"/api/orgs/{org['id']}"
    assert client.post("/api/orgs", json={"user_id": admin, "name": "Again"}).status_code == 409
    assert client.post("/api/orgs/join", json={"user_id": admin, "code": org["invite_code"]}).status_code == 409
    real_get = orgs.AsyncSession.get

    async def vanished(self, model, ident, **kw):
        return None if model is Organisation else await real_get(self, model, ident, **kw)

    with monkeypatch.context() as patch:
        patch.setattr(orgs.AsyncSession, "get", vanished)
        assert client.post("/api/orgs/join", json={"user_id": other, "code": org["invite_code"]}).status_code == 404
    monkeypatch.setattr(orgs, "FREE_SEATS", 2)
    joined = ok(client.post("/api/orgs/join", json={"user_id": other, "code": org["invite_code"]}))["org"]
    full = client.post("/api/orgs/join", json={"user_id": third, "code": org["invite_code"]})
    assert full.status_code == 409 and "seats are taken" in full.json()["detail"]
    mine = next(m["id"] for m in joined["members"] if m["you"])
    boss = next(m["id"] for m in joined["members"] if not m["you"])
    def role(who, member, value):
        return client.put(f"{base}/members/{member}", json={"user_id": who, "role": value})
    assert role(admin, "nope", "admin").status_code == 404
    assert role(admin, boss, "lecturer").status_code == 409
    ok(role(admin, boss, "admin"))
    def drop(who, member):
        return client.delete(f"{base}/members/{member}", params={"user_id": who})
    assert drop(other, boss).status_code == 403
    assert drop(admin, "nope").status_code == 404
    assert drop(admin, boss).status_code == 409
    teaching = ok(client.post("/api/modules", json={"user_id": admin, "name": "Physics"}))["teaching"][0]
    def share(who, module, shared):
        return client.put(f"{base}/modules/{module}", json={"user_id": who, "shared": shared})
    assert share(other, teaching["id"], True).status_code == 404
    monkeypatch.setattr(orgs, "MAX_MODULES", 0)
    assert share(admin, teaching["id"], True).status_code == 409
    monkeypatch.setattr(orgs, "MAX_MODULES", 100)
    ok(share(admin, teaching["id"], True))
    ok(share(admin, teaching["id"], True))
    second = ok(client.post("/api/modules", json={"user_id": admin, "name": "Chemistry"}))["teaching"]
    ok(share(admin, next(m["id"] for m in second if m["name"] == "Chemistry"), True))
    for n in range(3):
        code = chain(client, admin, course="Physics", max_turns=1)
        ok(client.post(f"/api/sessions/{code}/turns", data={"turn_index": 0, "user_id": make_user(f"s{n}"), "text": WRONG}))
    totals = ok(client.get(f"{base}/insights", params={"user_id": other}))["totals"]
    assert totals["modules"] == 1 and totals["students"] == 3

    def pay(path, who=admin):
        return client.post(f"{base}/billing/{path}", json={"user_id": who})
    assert pay("checkout").status_code == 503 and pay("portal").status_code == 503
    setting(stripe_secret_key="sk", stripe_price_id="price", stripe_webhook_secret="whsec")
    assert pay("portal").status_code == 409
    web.on("checkout/sessions", body={"url": "http://insecure"})
    assert pay("checkout").status_code == 502

    async def customer(s):
        found = await s.get(Organisation, org["id"])
        found.stripe_customer_id = "cus_1"

    db(customer)
    web.on("billing_portal", status=400, body={})
    assert pay("portal").status_code == 502
    web.on("checkout/sessions", body={"url": "https://pay.test"})
    assert ok(pay("checkout"))["url"] == "https://pay.test"
    assert web.calls[-1].content.count(b"customer=cus_1") == 1

    def event(body, status=200):
        raw = json.dumps(body).encode()
        stamp = str(int(time.time()))
        sig = hmac.new(b"whsec", stamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
        reply = client.post("/api/billing/webhook", content=raw,
                            headers={"stripe-signature": f"t={stamp},v1={sig}"})
        assert reply.status_code == status, reply.text
        return reply.json()

    event({"type": "x"}, 400)
    updated = {"type": "customer.subscription.updated", "created": 5,
               "data": {"object": {"id": "sub_1", "status": "active", "metadata": {"org_id": "missing"}}}}
    assert event(updated) == {"received": True, "applied": False}
    updated["data"]["object"] = {"id": "sub_1", "status": "active"}
    assert not event(updated)["applied"]
    updated["data"]["object"]["metadata"] = {"org_id": org["id"]}
    assert event(updated)["applied"]
    assert not event({**updated, "created": 1})["applied"]
    assert pay("checkout").status_code == 409
    ok(drop(other, mine))
    assert client.delete(f"{base}/members/{boss}", params={"user_id": admin}).status_code == 409
    monkeypatch.setattr(orgs, "MAX_EVENT", 4)
    event(updated, 413)
    setting(stripe_webhook_secret="")
    event(updated, 503)


def test_billing_rules():
    class Org:
        stripe_subscription_id = "sub"
        stripe_customer_id = None
        subscription_status = "canceled"
        billing_event_at = 0

    assert not billing.apply(Org(), "customer.subscription.updated", {"id": "sub", "status": "active"}, 1)
    assert not billing.apply(Org(), "customer.subscription.updated", {"id": "", "status": "active"}, 1)
    assert billing.apply(Org(), "customer.subscription.updated", {"id": "new", "status": "past_due"}, 1)
    live = Org()
    live.subscription_status = "active"
    assert not billing.apply(live, "customer.subscription.updated", {"id": "new", "status": "past_due"}, 1)
    assert not billing.apply(Org(), "customer.subscription.updated", {"id": "x", "status": "active", "customer": {"a": 1}}, 1)
    assert not billing.apply(Org(), "checkout.session.completed", {"mode": "payment"}, 1)
    assert billing._text({"id": "x"}) == "x"
    assert not billing.verify(b"", "t=abc", "s")


def test_stripe_check(run, setting, web):
    assert "Set STRIPE_SECRET_KEY" in run(billing.check)[1]
    setting(stripe_secret_key="sk", stripe_price_id="price/1", stripe_webhook_secret="w")
    web.on("/v1/prices/", status=401, body={})
    assert "refused" in run(billing.check)[1]
    web.on("/v1/prices/", body={"active": False})
    assert "recurring" in run(billing.check)[1]
    web.on("/v1/prices/", body={"active": True, "recurring": {}})
    assert not run(billing.check)[0]
    web.on("/v1/prices/", body={"active": True, "recurring": {"interval": "month"}, "livemode": False})
    assert "test-mode" in run(billing.check)[1]


def test_small_leftovers(db, make_user):
    uid = make_user("Xp")

    async def award(s):
        return await xp.award(s, uid, "knowledge_repair")

    assert len(db(award)) == 1


def test_lecturer_dashboard(client, make_user, db, monkeypatch, run):
    teacher = make_user("Lecturer", "educator")
    students = [make_user(f"S{i}") for i in range(4)]
    assert client.get("/api/lecturer/insights", params={"user_id": students[0]}).status_code == 403
    empty = ok(client.get("/api/lecturer/insights", params={"user_id": teacher}))
    assert empty["live"]["recommendation"] is None and empty["live"]["students"] == 0
    code = chain(client, teacher, max_turns=6)
    for i, uid in enumerate(students[:3]):
        ok(client.post(f"/api/sessions/{code}/turns", data={"turn_index": i, "user_id": uid, "text": WRONG if i != 1 else RIGHT}))
    ok(client.post(f"/api/sessions/{code}/turns", data={"turn_index": 3, "user_id": teacher, "text": RIGHT}))
    ok(client.post(f"/api/sessions/{code}/ai-turns", json={"user_id": teacher}))
    ok(client.post(f"/api/sessions/{code}/finish", json={"user_id": teacher}))
    ok(client.post(f"/api/sessions/{code}/repairs", data={"user_id": students[0], "text": WRONG}))

    async def orphan(s):
        room = await s.scalar(select(ChainSession).where(ChainSession.code == code))
        room.turns[0].changes[0].key_point_id = "removed-point"
        s.add(GameDoc(id=new_id(), kind="boss", data={
            "session": room.id, "players": [{"id": teacher, "name": "Lee"}, {"id": students[1], "name": "Bo"}],
            "points": [{"id": "p", "text": "Heat moves"}],
            "turns": [{"player": "Bo", "hit": ["Heat moves"]}, {"player": "Lee", "hit": ["Heat moves"]}]}))

    db(orphan)
    offline = chain(client, teacher, offline=True)
    ok(client.post(f"/api/sessions/{offline}/turns", data={"turn_index": 0, "user_id": students[3], "text": WRONG}))
    chain(client, teacher)
    duel = ok(client.post("/api/duels", json={"user_id": teacher, "topic": "Stacks",
                                              "key_points": ["A stack is last in first out"]}))
    for uid in (teacher, students[0]):
        ok(client.post(f"/api/duels/{duel['id']}/submit", json={"user_id": uid, "text": "no"}))
    ok(client.post("/api/duels", json={"user_id": teacher, "topic": "Open", "key_points": ["a b"], "offline": True}))
    boss = ok(client.post("/api/boss", json={"user_id": teacher, "session_code": code}))
    ok(client.post(f"/api/boss/{boss['id']}/join", json={"user_id": students[1]}))
    for uid in (teacher, students[1]):
        reply = client.post(f"/api/boss/{boss['id']}/answer", json={"user_id": uid, "text": HEAT[1]})
        assert reply.status_code in (200, 409)
    question = next(q for q in bank.QUESTIONS if q["topic"] == bank.TOPICS[0])
    wrong = (question["answer"] + 1) % len(question["choices"])

    module = ok(client.post("/api/modules", json={"user_id": teacher, "name": "Heat"}))["teaching"][0]["id"]

    async def seed(s):
        for i, (uid, choice, confidence) in enumerate(((students[0], wrong, 95), (students[1], wrong, 10),
                                                       (students[2], question["answer"], 90))):
            s.add(CalibrationAnswer(id=new_id(), user_id=uid, topic=question["topic"], question_id=question["id"],
                                    confidence=confidence, correct=choice == question["answer"], course_id=module))
        s.add(CalibrationAnswer(id=new_id(), user_id=students[0], topic="Gone", question_id="removed",
                                confidence=50, correct=True, course_id=module))
        for i, (uid, confidence, accuracy) in enumerate(((students[0], 90, 0), (students[1], 20, 0),
                                                         (students[2], 80, 100))):
            s.add(ConfidenceRecord(id=new_id(), user_id=uid, topic="Records", source="interview", question="Q",
                                   confidence=confidence, accuracy=accuracy, course_id=module,
                                   points=[{"text": "Idea"}] if i else []))
        s.add(GameDoc(id=new_id(), kind="duel", data={"owner": "someone", "done": True, "players": {}}))

    db(seed)
    live = ok(client.get("/api/lecturer/insights", params={"user_id": teacher}))["live"]
    assert live["students"] == 4 and live["recommendation"]["source"] == "rules"
    assert live["sources"]["boss"] == 2 and live["sources"]["duels"] == 1
    heat = next(t for t in live["topics"] if t["topic"] == "Heat pumps")
    assert heat["misconceptions"] and heat["repair_rate"] is not None
    ok(client.get("/api/lecturer/insights", params={"user_id": teacher}, headers=AGENT))
    ai(monkeypatch, insight, replies={schemas.TeachingNote: {"advice": " Revisit. "}})
    assert ok(client.get("/api/lecturer/insights", params={"user_id": teacher}))["live"]["recommendation"] == {
        "text": "Revisit.", "source": "ai", "topic": live["recommendation"]["topic"],
        "concept": live["recommendation"]["concept"]}
    nothing = [{"topic": "T", "concepts": [{"concept": "c", "pct": 0, "students": 3}]}]
    assert run(insight._recommend, nothing, {}, nothing, {}) is None
    assert run(insight._calibration_by_topic, None, set(), []) == {}


def test_tutor_privacy_and_offline_guide_answer(client, make_user):
    owner, speaker, outsider = make_user("Own", "educator"), make_user("Spk"), make_user("Out")
    code = chain(client, owner)
    turn = ok(client.post(f"/api/sessions/{code}/turns", data={"turn_index": 0, "user_id": speaker, "text": WRONG}))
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


def test_lecturer_advice_wording():
    top = {"concept": "Entropy?", "pct": 60, "students": 5}
    topic = {"topic": "Heat", "repair_rate": 20}
    assert "explain it back" in insight._rules_text(top, topic, {"verdict": "overconfident"})
    assert "plan time" in insight._rules_text(top, topic, {"verdict": "calibrated"})
    assert insight._rules_text(top, {**topic, "repair_rate": None}, None).endswith("at some point.")
