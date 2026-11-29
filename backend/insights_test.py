import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-insights-")
os.environ.update({"DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/insights.db", "STORAGE_DIR": f"{tmp}/storage",
                   "REQUIRE_CLOUD_CONSENT": "1", "WHISPER_OFFLINE_ONLY": "", "AUTH0_DOMAIN": "", "TIGER_DATABASE_URL": "",
                   "INSIGHTS_MIN_STUDENTS": "1"})
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "YOUTUBE_API_KEY", "MISTRAL_API_KEY",
            "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY", "ELEVENLABS_API_KEY"):
    os.environ[key] = ""
os.environ.update({"GROQ_API_KEY": "fake-groq", "ANALYSIS_PROVIDER": "groq", "INTERVIEW_PROVIDER": "groq"})

import json

from fastapi.testclient import TestClient

from app.ai import llm
from app.config import settings
from app.main import app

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


MOVES = "A heat pump moves heat from outside to inside | wrong: creates heat"
ENERGY = "Energy is conserved in the whole process | wrong: energy is used up"
GOOD = "A heat pump moves heat from outside to inside. Energy is conserved in the whole process."
BAD_PUMP = "A heat pump creates heat. Energy is conserved in the whole process."
BAD_ENERGY = "A heat pump moves heat from outside to inside. The energy is used up."
REFERENCE = "A heat pump moves heat from outside to inside, and energy is conserved in the whole process."

assert settings.insights_min_students == 3, "the privacy floor cannot be lowered"

with TestClient(app) as c:
    def user(name, role="student"):
        return expect(c.post("/api/users", json={"name": name, "role": role}))["id"]

    boss = user("Dr Reid", "educator")
    students = [user(f"Student {i}") for i in range(8)]
    pupil = students[0]
    rival = user("Dr Other", "educator")
    assert c.get("/api/insights", params={"user_id": pupil}).status_code == 403
    assert c.post("/api/insights/advice", json={"user_id": pupil}).status_code == 403

    def room(turns, course="Thermodynamics", offline=False, finish=True, points=(MOVES, ENERGY)):
        made = expect(c.post("/api/sessions", json={"owner_id": boss, "topic": "Heat pumps", "max_turns": 6,
                                                    "course": course, "offline": offline}))
        base = f"/api/sessions/{made['code']}"
        expect(c.post(f"{base}/reference", data={"user_id": boss, "text": REFERENCE}))
        expect(c.put(f"{base}/key-points", json={"user_id": boss, "key_points": list(points)}))
        for index, (who, text) in enumerate(turns):
            expect(c.post(f"{base}/turns", data={"user_id": who, "turn_index": index, "text": text}))
        if finish:
            expect(c.post(f"{base}/finish", json={"user_id": boss}))
        return made["code"]

    def look(**params):
        return expect(c.get("/api/insights", params={"user_id": boss, **params}))

    empty = look()
    assert not empty["enough"] and empty["students"] == 0 and empty["concepts"] == [] and empty["repair"] is None

    first = room([(students[0], BAD_PUMP), (students[1], BAD_PUMP)])
    small = look()
    assert small["students"] == 2 and not small["enough"], small
    assert small["misconceptions"] is None and small["recommendation"] is None and small["materials"] == []
    print("privacy: nothing is shown for fewer than 3 students")

    second = room([(students[2], BAD_PUMP), (students[3], GOOD)])
    third = room([(students[4], GOOD), (students[5], BAD_ENERGY), (boss, BAD_PUMP)])
    running = room([(students[6], BAD_PUMP)], finish=False)
    report = look(course="thermodynamics")
    assert report["students"] == 6 and report["rooms"] == 3 and report["running"] == 1, report
    rows = {r["concept"]: r for r in report["concepts"]}
    pump = rows["A heat pump moves heat from outside to inside"]
    energy = rows["Energy is conserved in the whole process"]
    assert pump["students"] == 4, "students who only heard the changed version aren't counted"
    assert pump["misunderstood"] == 50 and pump["common_mistake"] == "creates heat", pump
    assert energy["students"] == 6 and energy["misunderstood"] == 17, energy
    assert report["concepts"][0] == pump and report["misconceptions"] == 2, report
    assert report["recurring"] == [], "a mistake held by fewer than 3 students isn't listed"
    assert report["repair"] == {"broken": 0, "repaired": 0, "rate": None, "unrepaired_rooms": 3}, report["repair"]
    assert report["recommendation"]["concept"] == pump["concept"] and "50%" in report["recommendation"]["why"]
    assert report["materials"][0]["rooms"] == 3 and report["materials"][0]["students"] == 6
    assert report["materials"][0]["first_listen"] is not None
    dump = json.dumps(report)
    assert not any(secret in dump for secret in [*students, "Student ", BAD_PUMP, BAD_ENERGY]), "no names or quotes"
    print("analytics: only students who heard an idea intact are counted, running chains and the guide are not")

    expect(c.post(f"/api/sessions/{first}/repairs", data={"user_id": students[0], "text": GOOD}))
    expect(c.post(f"/api/sessions/{third}/repairs", data={"user_id": students[4], "text": BAD_ENERGY}))
    repair = look()["repair"]
    assert repair == {"broken": 2, "repaired": 1, "rate": 50, "unrepaired_rooms": 1}, repair
    print("repair rate: broken ideas recovered, out of rooms that attempted a repair")

    expect(c.put(f"/api/sessions/{running}/course", json={"user_id": students[0], "course": "Mine"}), 403)
    moved = expect(c.put(f"/api/sessions/{third}/course", json={"user_id": boss, "course": "  Second   year "}))
    assert moved["course"] == "Second year"
    assert expect(c.get(f"/api/sessions/{third}", params={"user_id": students[4]}))["course"] is None
    listed = look(course="Thermodynamics")
    assert listed["modules"] == ["Second year", "Thermodynamics"] and listed["rooms"] == 2, listed
    assert look(course="Second year")["students"] == 2 and look()["rooms"] == 3
    assert next(r for r in listed["room_list"] if r["code"] == third)["module"] == "Second year"
    other = expect(c.get("/api/insights", params={"user_id": rival}))
    assert other["rooms"] == 0 and other["room_list"] == [] and other["modules"] == []
    lecture = expect(c.post("/api/lecture", json={
        "user_id": boss, "title": "Entropy", "course": "Thermodynamics", "students": 2, "points": 2,
        "notes": "Entropy measures how spread out energy is. Total entropy never decreases in an isolated system."}))
    assert lecture["course"] == "Thermodynamics" and look(course="Thermodynamics")["students"] == 4, "AI isn't counted"
    expect(c.post("/api/sample", json={"user_id": boss}))
    assert look()["students"] == 6
    print("modules: rooms group by module, other users see only their own, AI participants are never counted")

    hidden = room([(students[6], BAD_PUMP), (students[7], BAD_PUMP)], course="Secret", offline=True,
                  points=("The offline idea moves heat | wrong: creates heat",))
    agent = {"X-Whisper-Client": "agent"}
    assert look()["students"] == 8
    seen = expect(c.get("/api/insights", params={"user_id": boss}, headers=agent))
    assert seen["students"] == 6 and "Secret" not in seen["modules"], seen
    assert hidden not in [r["code"] for r in seen["room_list"]]
    print("offline rooms: counted for the lecturer, withheld from the chat agents")

    ask = {"user_id": boss}
    advice = expect(c.post("/api/insights/advice", json=ask))
    assert advice["by"] == "rules" and advice["note"] and model_prompts == [], advice
    expect(c.put("/api/consent", json={**ask, "names": ["Dr Reid"], "providers": ["groq"]}))
    model_replies.append(json.dumps({"recommendation": "Contrast moving heat with making it.", "why": "It leads."}))
    advice = expect(c.post("/api/insights/advice", json=ask))
    assert advice == {"text": "Contrast moving heat with making it.", "why": "It leads.", "concept": None,
                      "by": "groq", "note": None}, advice
    sent = model_prompts[0]
    assert "heat pump" in sent and "offline idea" not in sent and "Student" not in sent and BAD_PUMP not in sent, sent
    assert [e["purpose"] for e in expect(c.get("/api/data-log", params=ask))] == ["analysis: TeachingAdvice"]
    advice = expect(c.post("/api/insights/advice", json={**ask, "course": "Secret"}))
    assert len(model_prompts) == 1, "offline-room results never reach a provider"
    assert advice["by"] == "rules" and "Secret" not in advice["text"], advice
    print("ai advice: needs consent, sends only concept figures, never offline rooms or student words")

    sample = expect(c.get("/api/insights/example"))
    assert sample["example"] and sample["module"] == "Thermodynamics"
    assert (sample["students"], sample["misconceptions"], sample["repair"]["rate"]) == (48, 12, 83), sample
    assert [(r["concept"], r["misunderstood"]) for r in sample["concepts"]] == [
        ("Heat transfer vs generation", 68), ("Coefficient of performance", 54), ("Entropy", 42),
        ("Conservation of energy", 18)], sample["concepts"]
    assert sample["recommendation"]["text"] == ("Revisit the distinction between heat transfer and generation "
                                                "during the next lecture.")
    assert all(item["students"] >= 3 for item in sample["recurring"])
    print("example class: 48 students, 12 misconceptions, 83% repair rate, 68/54/42/18%")

    expect(c.delete(f"/api/sessions/{second}", params={"user_id": boss}))
    assert look(course="Thermodynamics")["students"] == 2 and not look(course="Thermodynamics")["enough"]
    print("room deletion removes its results")

print("ALL INSIGHTS CHECKS PASSED")
