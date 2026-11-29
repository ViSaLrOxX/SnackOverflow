import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-learning-")
os.environ.update({"DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/learning.db", "STORAGE_DIR": f"{tmp}/storage",
                   "REQUIRE_CLOUD_CONSENT": "1", "WHISPER_OFFLINE_ONLY": "", "AUTH0_DOMAIN": "", "TIGER_DATABASE_URL": ""})
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "YOUTUBE_API_KEY", "MISTRAL_API_KEY",
            "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY", "ELEVENLABS_AGENT_ID",
            "ELEVENLABS_FACILITATOR_AGENT_ID", "ELEVENLABS_SOCRATIC_AGENT_ID"):
    os.environ[key] = ""
os.environ.update({"GROQ_API_KEY": "fake-groq", "INTERVIEW_PROVIDER": "groq", "ANALYSIS_PROVIDER": "groq",
                   "ELEVENLABS_API_KEY": "fake-eleven"})

import asyncio
import json

import httpx
from fastapi.testclient import TestClient

from app import socratic_agent
from app.ai import llm
from app.config import settings
from app.main import app
from app.services import confidence as calibration, guided as socratic
from app.wc.socratic_bank import BY_ID, QUESTIONS

model_calls, web_calls, model_replies = [], [], []


async def fake_model(system, prompt, schema):
    model_calls.append((schema.__name__, prompt))
    if not model_replies:
        raise RuntimeError("no real model in tests")
    return model_replies.pop(0)


for provider in list(llm._CALLS):
    llm._CALLS[provider] = fake_model


def answer(request):
    web_calls.append((request.method, request.url.host, request.url.path))
    path = request.url.path
    if path == "/v1/convai/tools":
        return httpx.Response(200, json={"id": f"tool{len(web_calls)}"})
    if path == "/v1/convai/agents/create":
        return httpx.Response(200, json={"agent_id": "agent_socratic"})
    if path.endswith("/get-signed-url"):
        return httpx.Response(200, json={"signed_url": "wss://example.test/signed"})
    return httpx.Response(500)


real_init = httpx.AsyncClient.__init__


def fake_init(self, *args, **kwargs):
    kwargs["transport"] = httpx.MockTransport(answer)
    real_init(self, *args, **kwargs)


httpx.AsyncClient.__init__ = fake_init


def expect(r, code=200):
    assert r.status_code == code, f"{r.request.method} {r.request.url.path}: {r.status_code} != {code}: {r.text}"
    return r.json()


SAMPLES = {
    "elec-resistor": (
        ["The current is the same on both sides, and the resistor dissipates energy as heat.",
         "The current does not decrease. Charge is conserved so the current is unchanged and electrical energy turns into heat.",
         "The same current flows in and out. What drops is the energy.",
         "The resistor does not consume current. The current stays the same and energy is lost as heat.",
         "The current stays the same and the voltage drops, so energy is dissipated."],
        ["Because the resistor consumes current.", "The resistor uses up some of the current so less current comes out.",
         "Current decreases because the resistor absorbs the electrons.", "The current is lower after the resistor.",
         "Current is not the same after a resistor."]),
    "elec-parallel": (
        ["The total current increases because each resistor gets the full battery voltage.",
         "The battery current doubles since the total resistance halves."],
        ["The current halves because it splits in half.", "Total current decreases because total resistance increases.",
         "The current doesn't increase."]),
    "thermo-pump": (
        ["It moves heat from the cold outside air into the house, and the electricity runs the compressor that pumps it.",
         "It doesn't create heat. It transfers heat from outside and uses electrical work to push it uphill."],
        ["The heat pump creates extra heat from the electricity.", "It generates heat much more efficiently."]),
    "thermo-spoon": (
        ["They are at the same temperature, but metal conducts heat away from your hand faster.",
         "Both are at room temperature. The metal draws heat from your skin more quickly."],
        ["The metal is colder than the wood.", "Metal has a lower temperature, so cold flows into your hand.",
         "They are not at the same temperature."]),
    "mech-vacuum": (
        ["With no air they land at the same time, because more weight comes with more inertia.",
         "They hit together: F = ma, so the extra mass cancels the extra force.",
         "There is no air and both land together, since a bigger force acts on a bigger mass."],
        ["The hammer lands first because heavier objects fall faster.", "The heavier one falls faster.",
         "They don't land at the same time, the hammer wins."]),
    "mech-third-law": (
        ["The forces are equal and opposite, but the car has less mass so it has a bigger acceleration.",
         "Both feel the same force by Newton's third law. The smaller mass of the car means a larger deceleration."],
        ["The lorry exerts a bigger force on the car.", "The car experiences a larger force because it is small.",
         "The lorry, because it is bigger.", "The forces are not equal."]),
}


def marking():
    assert set(SAMPLES) == set(BY_ID)
    failures = []
    for bank_id, (right, wrong) in SAMPLES.items():
        q = BY_ID[bank_id]
        for text, want in [(t, "right") for t in right] + [(t, "wrong") for t in wrong]:
            statuses, by = asyncio.run(socratic.mark(q["topic"], q["question"], q["points"], text))
            got = calibration.score(statuses)
            assert by == "rules"
            if (want == "right" and got < 100) or (want == "wrong" and got > 25):
                failures.append(f"{bank_id} [{want}] {got} {statuses}: {text}")
    assert not failures, "\n".join(failures)
    print(f"marking: {sum(len(a) + len(b) for a, b in SAMPLES.values())} sample answers to "
          f"{len(QUESTIONS)} built-in questions scored as expected")


def thresholds():
    thermo, electronics, mechanics = calibration.view(95, 40), calibration.view(50, 90), calibration.view(85, 85)
    assert thermo["calibration"] == "overconfident" and thermo["revise"]
    assert electronics["calibration"] == "underconfident" and not electronics["revise"]
    assert mechanics["calibration"] == "calibrated" and not mechanics["revise"]
    assert calibration.view(30, 0)["calibration"] == "overconfident" and not calibration.view(30, 0)["revise"]
    print("calibration: 95/40 overconfident and flagged, 50/90 underconfident, 85/85 well calibrated")


marking()
thresholds()
model_calls.clear()

with TestClient(app) as c:
    ana, bo = (expect(c.post("/api/users", json={"name": n}))["id"] for n in ("Ana", "Bo"))
    mine = {"user_id": ana}

    def start(**body):
        return expect(c.post("/api/practice", json={**mine, **body}))

    def rate(item, value):
        return expect(c.put(f"/api/practice/{item['id']}/confidence", json={**mine, "confidence": value}))

    def check(bank_id, value, text):
        item = start(mode="check", bank_id=bank_id)
        rate(item, value)
        return expect(c.post(f"/api/practice/{item['id']}/answer", json={**mine, "text": text}))

    assert len(expect(c.get("/api/practice/questions"))) == len(QUESTIONS)
    assert expect(c.get("/api/confidence", params=mine))["topics"] == []

    item = start(mode="check", topic="electronics")
    assert item["topic"] == "Electronics" and item["answer"] is None and item["reached"] == []
    expect(c.post(f"/api/practice/{item['id']}/answer", json={**mine, "text": "It stays the same."}), 409)
    expect(c.put(f"/api/practice/{item['id']}/confidence", json={**mine, "confidence": 101}), 422)
    for odd in (True, 50.5, "50"):
        expect(c.put(f"/api/practice/{item['id']}/confidence", json={**mine, "confidence": odd}), 422)
    expect(c.put(f"/api/practice/{item['id']}/confidence", json={"user_id": bo, "confidence": 5}), 404)
    rate(item, 50)
    picked = next(q["id"] for q in QUESTIONS if q["question"] == item["question"])
    done = expect(c.post(f"/api/practice/{item['id']}/answer", json={**mine, "text": SAMPLES[picked][0][0]}))
    assert done["result"]["accuracy"] == 100 and done["result"]["calibration"] == "underconfident", done
    expect(c.put(f"/api/practice/{item['id']}/confidence", json={**mine, "confidence": 90}), 409)
    expect(c.post(f"/api/practice/{item['id']}/answer", json={**mine, "text": "Again."}), 409)

    thermo = check("thermo-pump", 95, SAMPLES["thermo-pump"][1][0])
    assert thermo["result"]["revise"] and thermo["result"]["calibration"] == "overconfident", thermo
    assert all(row["point"].startswith("Idea ") for row in thermo["result"]["rows"]), thermo["result"]["rows"]
    mech = check("mech-vacuum", 90, SAMPLES["mech-vacuum"][0][0])
    assert mech["result"]["calibration"] == "calibrated", mech
    report = expect(c.get("/api/confidence", params=mine))
    got = {t["topic"]: (t["calibration"], t["revise"]) for t in report["topics"]}
    assert got == {"Electronics": ("underconfident", False), "Thermodynamics": ("overconfident", True),
                   "Mechanics": ("calibrated", False)}, got
    assert report["topics"][0]["topic"] == "Thermodynamics" and report["overall"]["answers"] == 3
    assert [r["topic"] for r in report["revision"]] == ["Thermodynamics"] and report["revision"][0]["can_tutor"]
    assert "moves heat" not in json.dumps(report), "the report must not give the answer away"
    assert expect(c.get("/api/confidence", params={"user_id": bo}))["topics"] == []
    expect(c.post("/api/practice", json={"user_id": bo, "mode": "tutor",
                                         "record_id": report["revision"][0]["record_id"]}), 404)
    again = start(mode="tutor", record_id=report["revision"][0]["record_id"])
    assert again["question"] == BY_ID["thermo-pump"]["question"] and again["answer"] is None
    print("check yourself: confidence is taken first, then compared per topic; confident misses queue for revision")

    talk = start(mode="tutor", bank_id="elec-resistor")
    assert talk["question"] == "Why do you think current decreases after passing through a resistor?"
    rate(talk, 90)

    def say(text, via="text"):
        return expect(c.post(f"/api/practice/{talk['id']}/reply", json={**mine, "text": text, "via": via}))

    expect(c.post(f"/api/practice/{talk['id']}/reveal", json=mine), 409)
    step = say("Because the resistor consumes current.")
    assert step["history"][-1]["text"] == ("If less charge leaves the resistor than enters it, where would the "
                                           "remaining charge accumulate?"), step["history"]
    assert step["result"]["accuracy"] == 0 and step["result"]["revise"] and step["answer"] is None
    expect(c.put(f"/api/practice/{talk['id']}/confidence", json={**mine, "confidence": 10}), 409)
    step = say("It would accumulate inside the resistor. That doesn't make sense in a steady-state circuit.")
    assert step["history"][-1]["text"] == "Exactly. So what does the resistor actually dissipate?", step["history"]
    assert len(step["reached"]) == 1 and step["status"] == "active"
    step = say("Energy, as heat.", "voice")
    assert step["status"] == "resolved" and step["history"][-1]["text"] == socratic.DONE and len(step["answer"]) == 2
    assert step["result"]["accuracy"] == 0, "calibration keeps the unaided first answer"
    expect(c.post(f"/api/practice/{talk['id']}/reply", json={**mine, "text": "More."}), 409)
    flagged = expect(c.get("/api/confidence", params=mine))
    assert {t["topic"]: t["revise"] for t in flagged["topics"]}["Electronics"]
    print("socratic: the resistor dialogue leads from the misconception to energy without telling the answer")

    stuck = start(mode="tutor", bank_id="mech-vacuum")
    url = f"/api/practice/{stuck['id']}"
    seen = []
    for turn in range(3):
        stuck = expect(c.post(f"{url}/reply", json={**mine, "text": "I don't know."}))
        seen.append(stuck["history"][-1]["text"])
    assert len(set(seen)) == 3 and all(s.endswith("?") for s in seen) and stuck["can_reveal"], seen
    assert stuck["result"] is None, "no rating, so nothing is added to calibration"
    shown = expect(c.post(f"{url}/reveal", json=mine))
    assert shown["status"] == "revealed" and "same acceleration" in shown["history"][-1]["text"]

    own = start(mode="tutor", topic="Photosynthesis",
                fact="Plants release oxygen from water | wrong: oxygen from carbon dioxide")
    first = expect(c.post(f"/api/practice/{own['id']}/reply",
                          json={**mine, "text": "The oxygen from carbon dioxide is released."}))
    probe = first["history"][-1]["text"]
    assert probe.startswith("Suppose") and "water" not in probe, probe
    second = expect(c.post(f"/api/practice/{own['id']}/reply",
                           json={**mine, "text": "Plants release oxygen from water."}))
    assert second["status"] == "resolved", second
    expect(c.post("/api/practice", json={**mine, "mode": "tutor", "topic": "Quantum tunnelling"}), 400)
    expect(c.post("/api/practice", json={**mine, "mode": "tutor"}), 400)
    expect(c.post(f"/api/practice/{own['id']}/answer", json={**mine, "text": "x"}), 409)
    print("socratic: stuck learners get new angles, reveal opens after 3 tries, own facts work offline")

    before = expect(c.get("/api/confidence", params=mine))["overall"]["answers"]

    def answers():
        return expect(c.get("/api/confidence", params=mine))["overall"]["answers"]

    case = expect(c.post("/api/challenges/detective",
                         json={**mine, "topic": "Circuits", "fact": "Current is conserved in a series circuit"}))
    got = expect(c.post(f"/api/challenges/{case['id']}/answer",
                        json={**mine, "answer": "No idea, looks fine.", "confidence": 80}))
    assert got["calibration"]["confidence"] == 80 and "marked_by" not in got and answers() == before + 1
    got = expect(c.post("/api/daily/answer", json={**mine, "text": "Not sure at all.", "confidence": 75}))
    assert got["calibration"]["confidence"] == 75 and answers() == before + 2
    got = expect(c.post("/api/daily/answer", json={**mine, "text": "Still not sure.", "confidence": 5}))
    assert got["calibration"] is None and answers() == before + 2, "only the first daily try counts"
    expect(c.post("/api/daily/answer", json={"user_id": bo, "text": "No rating on the first try."}))
    got = expect(c.post("/api/daily/answer", json={"user_id": bo, "text": "Rated retry.", "confidence": 99}))
    assert got["calibration"] is None and expect(c.get("/api/confidence", params={"user_id": bo}))["topics"] == []
    boss = expect(c.post("/api/boss", json=mine))
    got = expect(c.post(f"/api/boss/{boss['id']}/answer", json={**mine, "text": "It moves heat.", "confidence": 60}))
    assert got["calibration"]["confidence"] == 60 and answers() == before + 3
    duel = expect(c.post("/api/duels", json={**mine, "topic": "Heat", "key_points": ["Heat flows from hot to cold"]}))
    expect(c.post(f"/api/duels/{duel['id']}/submit",
                  json={**mine, "text": "Heat flows from hot to cold.", "confidence": 40}))
    assert answers() == before + 3, "a duel is only scored once both people have explained"
    expect(c.post(f"/api/duels/{duel['id']}/submit",
                  json={"user_id": bo, "text": "Pressure builds up in the pipes.", "confidence": 90}))
    assert answers() == before + 4
    assert expect(c.get("/api/confidence", params={"user_id": bo}))["topics"][0]["calibration"] == "overconfident"
    for mode, added in (("technical", 1), ("behavioural", 0)):
        count = answers()
        iv = expect(c.post("/api/interviews", json={**mine, "mode": mode, "topic": "Stacks"}))
        got = expect(c.post(f"/api/interviews/{iv['id']}/answer",
                            data={**mine, "text": "A stack is last in first out.", "confidence": "85"}))
        assert (got["calibration"] is not None) == bool(added) and answers() == count + added, (mode, got)
    expect(c.post(f"/api/interviews/{iv['id']}/answer", data={**mine, "text": "x", "confidence": "400"}), 422)
    print("existing games: detective, daily, boss, duel and technical interview answers feed the same report")

    room = expect(c.post("/api/sessions", json={"owner_id": bo, "topic": "Cells", "max_turns": 3, "offline": True}))
    code, base = room["code"], f"/api/sessions/{room['code']}"
    expect(c.post(f"{base}/reference", data={"user_id": bo, "text": "Mitochondria release energy from glucose."}))
    expect(c.put(f"{base}/key-points",
                 json={"user_id": bo, "key_points": ["Mitochondria release energy from glucose | wrong: create energy"]}))
    turn = expect(c.post(f"{base}/turns", data={**mine, "turn_index": 0, "text": "Mitochondria create energy from nothing."}))
    expect(c.post("/api/practice", json={"user_id": bo, "mode": "tutor", "session_code": code,
                                         "turn_id": turn["turn_id"] if "turn_id" in turn else turn["id"]}), 403)
    expect(c.post("/api/practice", json={**mine, "mode": "tutor", "session_code": code, "turn_id": turn["id"]}), 403)
    expect(c.post(f"{base}/finish", json={"user_id": bo}))
    hidden = start(mode="tutor", session_code=code, turn_id=turn["id"])
    assert hidden["offline"] and hidden["consent_scope"] == "room" and hidden["answer"] is None
    rate(hidden, 99)
    expect(c.post(f"/api/practice/{hidden['id']}/reply", json={**mine, "text": "They create energy."}))
    agent = {"X-Whisper-Client": "agent"}
    assert "Cells" in [t["topic"] for t in expect(c.get("/api/confidence", params=mine))["topics"]]
    assert "Cells" not in [t["topic"] for t in expect(c.get("/api/confidence", params=mine, headers=agent))["topics"]]
    expect(c.get(f"/api/practice/{hidden['id']}", params=mine, headers=agent), 403)
    assert model_calls == [], "without consent nothing reaches a model"
    print("rooms: guidance on your own turn only; offline-room results stay away from agents and cloud")

    assert not expect(c.get("/api/health"))["socratic_voice"]
    voiced = start(mode="tutor", bank_id="thermo-spoon")
    voice_url = f"/api/practice/{voiced['id']}/voice"
    expect(c.post(voice_url, json=mine), 503)
    assert asyncio.run(socratic_agent.create_agent()) == "agent_socratic"
    assert len(web_calls) == len(socratic_agent.CLIENT_TOOLS) + 1, web_calls
    assert expect(c.get("/api/health"))["socratic_voice"]
    web_calls.clear()
    expect(c.post(voice_url, json=mine), 403)
    expect(c.post(voice_url, json={"user_id": bo}), 404)
    expect(c.post(f"/api/practice/{hidden['id']}/voice", json=mine), 409)
    assert web_calls == []
    expect(c.put("/api/consent", json={**mine, "names": ["Ana"], "providers": ["elevenlabs"]}))
    started = expect(c.post(voice_url, json=mine))
    assert started["signed_url"] == "wss://example.test/signed"
    assert started["variables"] == {"student_name": "Ana", "topic": "Thermodynamics",
                                    "opening_question": BY_ID["thermo-spoon"]["question"]}
    assert web_calls == [("GET", "api.elevenlabs.io", "/v1/convai/conversation/get-signed-url")], web_calls
    log = expect(c.get("/api/egress", params=mine))["entries"]
    assert [e["purpose"] for e in log] == ["Socratic voice tutor"], log
    assert [e["purpose"] for e in expect(c.get("/api/data-log", params=mine))] == ["Socratic voice tutor"]
    assert expect(c.get(f"/api/practice/{voiced['id']}", params=mine))["voice"] == {"configured": True,
                                                                                    "consented": True}
    print("voice: agent set up once; the private link needs consent, is logged, and never opens for offline rooms")

    object.__setattr__(settings, "elevenlabs_agent_id", "agent_tutor")
    web_calls.clear()
    tutor_url = "/api/tutor/signed-url"
    assert expect(c.get(tutor_url, params=mine))["signed_url"] == "wss://example.test/signed"
    expect(c.get(tutor_url, params={"user_id": bo}), 403)
    expect(c.get(tutor_url), 403)
    expect(c.get(tutor_url, params={**mine, "code": code}), 409)
    online = expect(c.post("/api/sessions", json={"owner_id": bo, "topic": "Waves", "max_turns": 3}))["code"]
    expect(c.get(tutor_url, params={"code": online}), 400)
    expect(c.get(tutor_url, params={**mine, "code": online}), 403)
    expect(c.get(tutor_url, params={"user_id": bo, "code": online}), 403)
    assert len(web_calls) == 1, web_calls
    expect(c.put(f"/api/sessions/{online}/consent",
                 json={"user_id": bo, "names": ["Bo"], "providers": ["elevenlabs"]}))
    expect(c.get(tutor_url, params={"user_id": bo, "code": online}))
    assert len(web_calls) == 2, web_calls
    print("voice tutor link: personal or room consent applies, outsiders and offline rooms are refused")

    expect(c.put("/api/consent", json={**mine, "names": ["Ana"], "providers": ["groq"]}))
    smart = start(mode="tutor", bank_id="elec-resistor")
    url = f"/api/practice/{smart['id']}/reply"
    model_calls.clear()
    model_replies.extend([
        json.dumps({"results": [{"key_point_index": 0, "status": "distorted", "evidence": "", "note": "n"},
                                {"key_point_index": 1, "status": "omitted", "evidence": "", "note": "n"}],
                    "transcription_concerns": "", "summary": "s"}),
        json.dumps({"reply": "Where would the missing charge go?", "covered": []})])
    got = expect(c.post(url, json={**mine, "text": "It eats current."}))
    assert [s for s, _ in model_calls] == ["TurnAnalysis", "SocraticTurn"], model_calls
    assert got["history"][-1] == {"role": "tutor", "text": "Where would the missing charge go?", "by": "groq"}
    model_replies.append(json.dumps({"reply": "The current is the same going into a resistor and coming out of it. "
                                              "Do you see?", "covered": []}))
    got = expect(c.post(url, json={**mine, "text": "Not sure."}))
    assert got["history"][-1]["by"] == "guided" and "same going into" not in got["history"][-1]["text"], got["history"]
    model_replies.append(json.dumps({"reply": "Lovely.", "covered": [0, 1, 7]}))
    got = expect(c.post(url, json={**mine, "text": "In equals out, and energy leaves as heat."}))
    assert got["status"] == "resolved" and got["history"][-1]["text"] == socratic.DONE, got
    got = expect(c.post("/api/challenges/detective",
                        json={**mine, "topic": "Circuits", "fact": "Current is conserved"}))
    assert any(s == "DetectiveCase" for s, _ in model_calls), "personal consent now reaches the arena"
    planned = [json.dumps({"question": "Why is the sky blue?", "key_points": ["Air scatters blue light more"]})]
    model_replies.extend(planned)
    made = start(mode="tutor", topic="Rayleigh scattering")
    assert made["question"] == "Why is the sky blue?" and made["answer"] is None
    print("ai tutor: model questions are used with consent, and a reply that gives the answer away is replaced")

    expect(c.delete(base, params={"user_id": bo}))
    expect(c.get(f"/api/practice/{hidden['id']}", params=mine), 404)
    assert "Cells" not in [t["topic"] for t in expect(c.get("/api/confidence", params=mine))["topics"]]
    print("room deletion removes its practice questions and calibration results")

print("ALL LEARNING CHECKS PASSED")
