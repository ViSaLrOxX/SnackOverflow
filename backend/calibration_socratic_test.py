import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-calsoc-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmp}/calsoc.db"
os.environ["STORAGE_DIR"] = f"{tmp}/storage"
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "YOUTUBE_API_KEY",
            "GROQ_API_KEY", "MISTRAL_API_KEY", "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY"):
    os.environ[key] = ""

from fastapi.testclient import TestClient

from app.main import app
from app.services import calibration, socratic
from app.wc import calibration_bank as bank
from app.wc.socratic_lessons import LESSONS

failures = []


def check(label, condition):
    if not condition:
        failures.append(label)
        print("FAIL", label)


def ok(r):
    assert r.status_code < 300, f"{r.request.method} {r.request.url} -> {r.status_code}: {r.text}"
    return r.json()


example = {e["topic"]: e for e in calibration.example()}
check("thermo example is a misconception risk", example["Thermodynamics"]["verdict"] == "misconception_risk")
check("electronics example is underconfident", example["Electronics"]["verdict"] == "underconfident")
check("mechanics example is calibrated", example["Mechanics"]["verdict"] == "calibrated")
check("overconfident without a misconception", calibration.classify(60, 30)["verdict"] == "overconfident")
check("high confidence and high accuracy is calibrated", calibration.classify(90, 85)["verdict"] == "calibrated")
check("bank has five questions per topic",
      all(sum(1 for q in bank.QUESTIONS if q["topic"] == t) == 5 for t in bank.TOPICS))
check("every answer index is valid", all(0 <= q["answer"] < len(q["choices"]) for q in bank.QUESTIONS))
check("lessons are reachable", all(
    all(step.get("next") in lesson["steps"] for step in lesson["steps"].values() if "next" in step)
    and all(t["goto"] in lesson["steps"] for step in lesson["steps"].values() for t in step.get("traps", []))
    for lesson in LESSONS.values()))

step, ask = socratic.opening("resistor")
check("resistor opens with the question", ask.startswith("Why do you think current decreases"))
r1 = socratic.respond("resistor", step, 0, "Because the resistor consumes current.")
check("consumes-current is probed, not corrected", "where would the remaining charge accumulate" in r1["tutor"])
r2 = socratic.respond("resistor", r1["step"], r1["attempts"], "It would accumulate inside the resistor.")
check("accumulation is challenged", "steady-state" in r2["tutor"] and "dissipate" in r2["tutor"])
r3 = socratic.respond("resistor", r2["step"], r2["attempts"], "It turns the energy into heat.")
check("heat answer finishes the lesson", r3["done"] and "heat" in r3["tutor"])
r4 = socratic.respond("resistor", step, 0, "The resistor does not consume current, it is the same on both sides.")
check("negated misconception is not trapped", "same" in r4["tutor"] and r4["step"] == "s2")
r5 = socratic.respond("resistor", step, 0, "I have no idea")
check("unsure student gets a hint", r5["tutor"].startswith("Not there yet") and r5["step"] == step)
state = (step, 0)
for _ in range(6):
    out = socratic.respond("resistor", state[0], state[1], "banana")
    state = (out["step"], out["attempts"])
    if out["done"]:
        break
check("stuck student always reaches the end", out["done"])
for lesson_id in LESSONS:
    key, _ = socratic.opening(lesson_id)
    guard, tries = 0, 0
    while guard < 20:
        out = socratic.respond(lesson_id, key, tries, "zzz")
        key, tries = out["step"], out["attempts"]
        guard += 1
        if out["done"]:
            break
    check(f"{lesson_id} cannot loop forever", out["done"])

PRAISE = ("Good", "Right", "Exactly", "Yes")
ROLE_CASES = [
    ("resistor", "s0", "The current is the same before and after.", True),
    ("resistor", "s0", "The current does not decrease, the voltage drops.", True),
    ("resistor", "s0", "Resistors do not use up current.", True),
    ("resistor", "s0", "Current is not conserved, it gets used up.", False),
    ("resistor", "s0", "It is not true that the current is equal.", False),
    ("resistor", "s0", "It is almost the same, no, it drops a lot.", False),
    ("resistor", "s0", "The resistor consumes current.", False),
    ("resistor", "s1", "It cannot accumulate anywhere.", True),
    ("resistor", "s1", "It would not build up, so nothing is lost.", True),
    ("resistor", "s1", "It would accumulate inside the resistor.", False),
    ("resistor", "s2", "It dissipates energy as heat.", True),
    ("resistor", "s2", "It does not dissipate energy.", False),
    ("resistor", "s2", "It dissipates the current.", False),
    ("thermo", "s0", "Heat flows from the drink into the ice.", True),
    ("thermo", "s0", "Heat flows from the ice into the drink.", False),
    ("thermo", "s0", "Cold flows from the ice into the drink.", False),
    ("thermo", "s0", "Heat does not flow, cold does.", False),
    ("thermo", "s0", "Energy is not what flows, cold is.", False),
    ("thermo", "s0", "Cold does not flow, heat does.", True),
    ("thermo", "s1", "It is losing energy.", True),
    ("thermo", "s1", "It is gaining coldness.", False),
    ("thermo", "s1", "It is not losing energy.", False),
    ("thermo", "s2", "Heat goes from hot to cold by itself and a fridge needs work from a compressor.", True),
    ("thermo", "s2", "Nothing is needed to move it the other way.", False),
    ("thermo", "s2", "It does not need work.", False),
    ("inertia", "s0", "There is no force needed.", True),
    ("inertia", "s0", "Nothing keeps it moving, the net force is zero.", True),
    ("inertia", "s0", "A constant forward force keeps it moving, not zero.", False),
    ("inertia", "s0", "It needs a force, not nothing.", False),
    ("inertia", "s0", "The force of the initial push keeps it moving.", False),
    ("inertia", "s1", "It would keep accelerating.", True),
    ("inertia", "s1", "It would not accelerate.", False),
    ("inertia", "s1", "It would stay constant.", False),
    ("inertia", "s2", "The net force is zero.", True),
    ("inertia", "s2", "The net force is not zero.", False),
    ("inertia", "s2", "There is a small forward force.", False),
    ("thermo", "s0", "Heat flows from hot to cold.", True),
    ("thermo", "s0", "Energy moves from the warmer drink to the colder ice.", True),
    ("thermo", "s0", "Heat flows from the drink into the ice.", True),
    ("thermo", "s0", "Cold flows from the ice into the drink.", False),
    ("thermo", "s0", "Cold flows into the drink.", False),
    ("thermo", "s0", "Heat flows from cold to hot.", False),
    ("resistor", "s0", "It is false that resistors use up current.", True),
    ("resistor", "s0", "It is untrue that the resistor consumes current.", True),
    ("resistor", "s0", "False, resistors use up current.", False),
    ("resistor", "s0", "Resistors use up current, that is not a myth.", False),
]
for lesson_id, step_key, text, expected in ROLE_CASES:
    out = socratic.respond(lesson_id, step_key, 0, text)
    check(f"{lesson_id} {step_key} {'praises' if expected else 'does not praise'}: {text}",
          out["tutor"].startswith(PRAISE) == expected)

with TestClient(app) as c:
    me = ok(c.post("/api/users", json={"name": "Cal", "role": "student"}))["id"]
    other = ok(c.post("/api/users", json={"name": "Dee", "role": "student"}))["id"]
    qs = ok(c.get("/api/calibration/questions", params={"topic": "Thermodynamics", "user_id": me}))["questions"]
    check("questions hide the answer", all("answer" not in q for q in qs) and len(qs) == 5)
    wrong = {q["id"]: next(i for i in range(4) if i != bank.BY_ID[q["id"]]["answer"]) for q in qs}
    last = None
    for q in qs[:3]:
        last = ok(c.post("/api/calibration/answer", json={"user_id": me, "question_id": q["id"],
                                                          "choice": wrong[q["id"]], "confidence": 95}))
    check("wrong answer is graded", last["correct"] is False and last["confident_error"] is True)
    topic = last["report"]["topics"][0]
    check("three confident errors flag a misconception", topic["verdict"] == "misconception_risk"
          and topic["confidence"] == 95 and topic["accuracy"] == 0)
    first = ok(c.post("/api/calibration/answer", json={"user_id": me, "question_id": "el1", "choice": 2,
                                                       "confidence": 30}))
    check("correct answer is graded", first["correct"] is True and first["confident_error"] is False)
    el = next(t for t in first["report"]["topics"] if t["topic"] == "Electronics")
    check("one answer is still collecting", el["verdict"] == "collecting")
    check("other users see nothing", ok(c.get("/api/calibration/report", params={"user_id": other}))["answered"] == 0)
    check("bad choice rejected", c.post("/api/calibration/answer", json={"user_id": me, "question_id": "el1",
                                                                         "choice": 9, "confidence": 50}).status_code == 422)
    check("unknown question rejected", c.post("/api/calibration/answer", json={
        "user_id": me, "question_id": "zz", "choice": 0, "confidence": 50}).status_code == 404)
    check("reset clears", ok(c.delete("/api/calibration/answers", params={"user_id": me}))["cleared"]
          and ok(c.get("/api/calibration/report", params={"user_id": me}))["answered"] == 0)

    lessons = ok(c.get("/api/socratic/lessons"))
    check("three lessons, voice off without a key", len(lessons["lessons"]) == 3 and lessons["voice"] is False)
    talk = ok(c.post("/api/socratic", json={"user_id": me, "lesson": "resistor"}))
    check("talk opens with a tutor question", talk["messages"][0]["role"] == "tutor")
    for text in ("Because the resistor consumes current.", "Inside the resistor.", "It dissipates energy as heat."):
        talk = ok(c.post(f"/api/socratic/{talk['id']}/reply", json={"user_id": me, "message": text}))
    check("talk completes with seven messages", talk["status"] == "complete" and len(talk["messages"]) == 7)
    check("finished talk refuses replies", c.post(f"/api/socratic/{talk['id']}/reply",
                                                  json={"user_id": me, "message": "hi"}).status_code == 409)
    check("other user cannot read the talk", c.get(f"/api/socratic/{talk['id']}",
                                                   params={"user_id": other}).status_code == 404)
    check("unknown lesson rejected", c.post("/api/socratic", json={"user_id": me, "lesson": "nope"}).status_code == 404)
    speak = c.post("/api/socratic/speak", json={"user_id": me, "text": "Hello"})
    check("no key means no audio, so the browser voice takes over", speak.status_code == 204)
    health = ok(c.get("/api/health"))
    check("health reports voice off", health["socratic_voice"] is False)

assert not failures, failures
print("OK")
