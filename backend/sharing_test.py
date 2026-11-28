import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-sharing-")
os.environ.update({"DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/sharing.db", "STORAGE_DIR": f"{tmp}/storage",
                   "REQUIRE_CLOUD_CONSENT": "1", "WHISPER_OFFLINE_ONLY": "", "AUTH0_DOMAIN": "", "TIGER_DATABASE_URL": "",
                   "INSIGHTS_MIN_STUDENTS": "3"})
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "YOUTUBE_API_KEY", "MISTRAL_API_KEY",
            "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY", "ELEVENLABS_API_KEY"):
    os.environ[key] = ""
os.environ.update({"GROQ_API_KEY": "fake-groq", "ANALYSIS_PROVIDER": "groq", "INTERVIEW_PROVIDER": "groq"})

import asyncio
import json

from fastapi.testclient import TestClient

from app import check
from app.ai import llm
from app.main import app
from app.wc.socratic_bank import BY_ID

model_prompts, model_replies = [], []


async def fake_model(system, prompt, schema):
    if schema.__name__ != "TeachingAdvice":
        raise RuntimeError("marking stays on the offline rules in this test")
    model_prompts.append(prompt)
    return model_replies.pop(0)


for provider in list(llm._CALLS):
    llm._CALLS[provider] = fake_model


def expect(r, code=200):
    assert r.status_code == code, f"{r.request.method} {r.request.url.path}: {r.status_code} != {code}: {r.text}"
    return r.json()


def advice(recommendation, why="It leads."):
    return json.dumps({"recommendation": recommendation, "why": why})


RESISTOR = BY_ID["elec-resistor"]
WRONG = "Because the resistor consumes current."
RIGHT = "The current is the same on both sides, and the resistor dissipates energy as heat."
FACT = "Current is the same on both sides of a resistor"

with TestClient(app) as c:
    def user(name):
        return expect(c.post("/api/users", json={"name": name, "role": "educator"}))["id"]

    boss, other = user("Dr Reid"), user("Dr Other")
    students = [user(f"Student {i}") for i in range(5)]
    agent = {"X-Whisper-Client": "agent"}

    def look(who=boss, headers=None, **params):
        return expect(c.get("/api/insights", params={"user_id": who, **params}, headers=headers or {}))

    def open_module(name, who=boss):
        made = expect(c.post("/api/modules", json={"user_id": who, "name": name}))
        return next(m for m in made["teaching"] if m["name"].casefold() == " ".join(name.split()).casefold())

    def join(student, module, code=200):
        return expect(c.post("/api/modules/join", json={"user_id": student, "code": module["join_code"],
                                                        "agree": True}), code)

    def check_resistor(student, text, confidence, offline=False, **extra):
        item = expect(c.post("/api/practice", json={"user_id": student, "mode": "check", "offline": offline,
                                                    **(extra or {"bank_id": "elec-resistor"})}))
        expect(c.put(f"/api/practice/{item['id']}/confidence", json={"user_id": student, "confidence": confidence}))
        return expect(c.post(f"/api/practice/{item['id']}/answer", json={"user_id": student, "text": text}))

    def daily(student, confidence=None, text="I am not sure."):
        body = {"user_id": student, "text": text}
        if confidence is not None:
            body["confidence"] = confidence
        return expect(c.post("/api/daily/answer", json=body))

    electronics = open_module("  Electronics ")
    assert electronics["name"] == "Electronics" and len(electronics["join_code"]) == 8 and electronics["members"] == 0
    assert open_module("electronics")["id"] == electronics["id"], "one module per name"

    before = students[0]
    check_resistor(before, WRONG, 90)
    body = {"user_id": before, "code": electronics["join_code"]}
    assert "Agree" in expect(c.post("/api/modules/join", json=body), 400)["detail"]
    expect(c.post("/api/modules/join", json={**body, "code": "ZZZZZZZZ", "agree": True}), 404)
    expect(c.post("/api/modules/join", json={"user_id": boss, "code": electronics["join_code"], "agree": True}), 409)
    mine = expect(c.post("/api/modules/join", json={**body, "code": " " + electronics["join_code"].lower(),
                                                    "agree": True}))
    assert mine["joined"] == [{"id": electronics["id"], "name": "Electronics", "lecturer": "Dr Reid", "current": True}]
    join(students[1], electronics)
    assert look()["students"] == 0, "work done before joining stays private"
    check_resistor(students[0], WRONG, 90)
    check_resistor(students[1], WRONG, 80)
    small = look()
    assert small["students"] == 2 and not small["enough"] and small["topics"] == [] and small["concepts"] == []
    print("sharing: opt-in only, from joining onwards, hidden below 3 students")

    join(students[2], electronics)
    check_resistor(students[2], RIGHT, 60)
    report = look(course="Electronics")
    assert report["enough"] and report["students"] == 3 and report["practice_students"] == 3, report
    assert report["rooms"] == 0 and report["repair"] is None and report["materials"] == [], report
    topic = report["topics"][0]
    assert topic["topic"] == RESISTOR["topic"] and topic["students"] == 3 and topic["rated_students"] == 3, topic
    assert topic["confidence"] == 77 and topic["confidently_wrong"] == 67 and topic["trusted"], topic
    assert topic["sources"] == ["check"] and topic["accuracy"] < topic["confidence"], topic
    concept = report["concepts"][0]
    assert concept["students"] == 3 and concept["misunderstood"] == 67 and concept["sources"] == ["check"], concept
    assert concept["common_mistake"] is None and report["recommendation"]["concept"] == concept["concept"], report
    assert "sure of an answer that missed" in report["recommendation"]["why"], report["recommendation"]
    assert not any(secret in json.dumps(report) for secret in [*students, "Student ", WRONG, RIGHT])
    assert look(who=other)["students"] == 0 and look(who=other)["modules"] == []
    print("practice: confidence vs accuracy and misunderstood ideas reach the owner as totals only")

    for who in students[:3]:
        daily(who)
    today = look()
    daily_topic = next(t for t in today["topics"] if "daily" in t["sources"])
    assert daily_topic["students"] == 3 and daily_topic["confidence"] is None and daily_topic["rated_students"] is None
    assert daily_topic["accuracy"] >= 0 and today["students"] == 3
    history = expect(c.get("/api/confidence", params={"user_id": students[0]}))
    assert daily_topic["topic"] not in [r["topic"] for r in history["topics"]], "unrated stays unrated"
    print("unrated results count towards accuracy, never towards confidence")

    for who in students[:3]:
        game = expect(c.post("/api/boss", json={"user_id": who}))
        expect(c.post(f"/api/boss/{game['id']}/answer", json={"user_id": who, "text": "Entropy.", "confidence": 90}))
        case = expect(c.post("/api/challenges/detective", json={"user_id": who, "topic": "Resistors", "fact": FACT}))
        expect(c.post(f"/api/challenges/{case['id']}/answer",
                      json={"user_id": who, "answer": "No idea.", "confidence": 95}))
        talk = expect(c.post("/api/interviews", json={"user_id": who, "mode": "technical", "topic": "Circuits"}))
        expect(c.post(f"/api/interviews/{talk['id']}/answer",
                      data={"user_id": who, "text": "Current flows.", "confidence": 90}))
        item = expect(c.post("/api/practice", json={"user_id": who, "mode": "tutor", "bank_id": "elec-parallel"}))
        expect(c.put(f"/api/practice/{item['id']}/confidence", json={"user_id": who, "confidence": 40}))
        expect(c.post(f"/api/practice/{item['id']}/reply", json={"user_id": who, "text": "It falls."}))
    secret_point = "A student wrote this private idea"
    duel = expect(c.post("/api/duels", json={"user_id": students[0], "topic": "Our duel", "key_points": [secret_point]}))
    for who in students[:2]:
        expect(c.post(f"/api/duels/{duel['id']}/submit", json={"user_id": who, "text": "Pass.", "confidence": 90}))
    two = look()
    assert "Our duel" not in json.dumps(two), "a topic only two students share is hidden"
    duel = expect(c.post("/api/duels", json={"user_id": students[2], "topic": "Our duel", "key_points": [secret_point]}))
    for who in (students[2], students[0]):
        expect(c.post(f"/api/duels/{duel['id']}/submit", json={"user_id": who, "text": "Pass.", "confidence": 90}))
    every = look()
    sources = {s for t in every["topics"] for s in t["sources"]}
    assert sources == {"check", "daily", "boss", "detective", "interview", "socratic", "duel"}, sources
    dumped = json.dumps(every)
    assert secret_point not in dumped and FACT not in json.dumps(every["concepts"]), "student text isn't listed"
    assert next(t for t in every["topics"] if t["topic"] == "Our duel")["trusted"] is False
    print("games, detective, interviews and the tutor all feed the totals; student-written ideas are not listed")

    model_replies.append(advice("Revisit resistors with the figure 12.5% in mind."))
    expect(c.put("/api/consent", json={"user_id": boss, "names": ["Dr Reid"], "providers": ["groq"]}))
    got = expect(c.post("/api/insights/advice", json={"user_id": boss}))
    assert got["by"] == "rules" and "isn't in your results" in got["note"] and "12.5" not in got["text"], got
    sent = model_prompts[-1]
    assert "practice_topics" in sent and "Our duel" not in sent and secret_point not in sent and FACT not in sent, sent
    assert "Student " not in sent and WRONG not in sent
    figure = next(t for t in look()["topics"] if t["trusted"] and t["confidently_wrong"])["confidently_wrong"]
    model_replies.append(advice("Contrast current with energy.", f"{figure}% were sure and missed it."))
    got = expect(c.post("/api/insights/advice", json={"user_id": boss}))
    assert got["by"] == "groq" and got["note"] is None, got
    print("ai advice: sends totals for lecturer or built-in topics only, and rejects invented percentages")

    maths = open_module("Maths")
    join(students[0], maths)
    mine = expect(c.get("/api/modules", params={"user_id": students[0]}))
    assert [m["current"] for m in mine["joined"]] == [False, True]
    check_resistor(students[0], RIGHT, 70)
    assert look(course="Maths")["students"] == 1
    expect(c.put("/api/modules/current", json={"user_id": students[0], "module_id": electronics["id"]}))
    expect(c.put("/api/modules/current", json={"user_id": students[4], "module_id": electronics["id"]}), 404)
    expect(c.delete(f"/api/modules/{maths['id']}", params={"user_id": other}), 404)
    left = expect(c.delete(f"/api/modules/{maths['id']}", params={"user_id": boss}))
    assert [m["name"] for m in left["teaching"]] == ["Electronics"] and "Maths" not in look()["modules"]
    own = expect(c.get("/api/confidence", params={"user_id": students[0]}))
    count = sum(t["answers"] for t in own["topics"])
    gone = expect(c.delete(f"/api/modules/{electronics['id']}/membership", params={"user_id": students[0]}))
    assert gone["joined"] == []
    after = look()
    assert after["students"] == 2 and not after["enough"], after
    own = expect(c.get("/api/confidence", params={"user_id": students[0]}))
    assert sum(t["answers"] for t in own["topics"]) == count, "leaving keeps the student's own history"
    check_resistor(students[0], WRONG, 90)
    assert look()["students"] == 2
    again = daily(students[0])
    assert again["calibration"] is None and look()["students"] == 2
    print("leaving or closing a module removes the results from the totals and keeps the student's own history")

    join(students[0], electronics)
    join(students[3], electronics)
    join(students[4], electronics)
    before_offline = look()["students"]
    check_resistor(students[3], WRONG, 90, offline=True)
    check_resistor(students[4], WRONG, 90, offline=True)
    assert look()["students"] == before_offline + 2
    assert look(headers=agent)["students"] == before_offline, "offline practice is withheld from agents"
    print("offline practice: counted for the lecturer, withheld from agents and AI advice")

    lecture = expect(c.post("/api/lecture", json={
        "user_id": other, "title": "Entropy", "course": "Physics", "students": 3, "points": 2,
        "notes": "Entropy measures how spread out energy is. Total entropy never decreases in an isolated system."}))
    base = f"/api/sessions/{lecture['code']}"
    if lecture["status"] == "active":
        expect(c.post(f"{base}/finish", json={"user_id": other}))
    people = look(who=other)
    assert people["students"] == 0 and not people["includes_ai"], people
    both = look(who=other, include_ai=True)
    assert both["students"] == 3 and both["includes_ai"] and both["enough"] and both["repair"] is not None, both
    model_replies.append(advice("Slow down on entropy."))
    expect(c.put("/api/consent", json={"user_id": other, "names": ["Dr Other"], "providers": ["groq"]}))
    got = expect(c.post("/api/insights/advice", json={"user_id": other, "include_ai": True}))
    assert got["by"] == "groq", got
    print("ai participants: excluded unless asked for, and flagged when included")

model_replies.append(advice("Revisit the distinction between heat transfer and generation.", "68% got it wrong."))
ok, detail = asyncio.run(check.check("recommendation"))
assert ok and "made-up example class" in detail and "heat transfer" in detail, detail
model_replies.append(advice("Revisit entropy.", "99% got it wrong."))
ok, detail = asyncio.run(check.check("recommendation"))
assert not ok and "99" in detail, detail
model_replies.append("not json")
ok, detail = asyncio.run(check.check("recommendation"))
assert not ok, detail
print("check command: passes a grounded answer, fails an invented figure or an unreadable reply")

print("ALL SHARING CHECKS PASSED")
