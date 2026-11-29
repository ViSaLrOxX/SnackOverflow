import asyncio
import os
import sys
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-insight-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmp}/insight.db"
os.environ["STORAGE_DIR"] = f"{tmp}/storage"
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "YOUTUBE_API_KEY",
            "GROQ_API_KEY", "MISTRAL_API_KEY", "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY"):
    os.environ[key] = ""

import httpx

from app.db import (CalibrationAnswer, ChainSession, ConceptChange, ConfidenceRecord, Course, GameDoc, KeyPoint,
                    RepairAttempt, SessionLocal, Turn, new_id)
from app.main import app
from app.wc import calibration_bank as bank

failures = []


def check(label, condition):
    if not condition:
        failures.append(label)
        print("FAIL", label)


async def seed(lecturer_id, students):
    async with SessionLocal() as db:
        session = ChainSession(id=new_id(), owner_id=lecturer_id, topic="Thermodynamics", status="complete",
                               reference_text="ref", mode="individual", visibility="private")
        kps = [KeyPoint(id=new_id(), idx=i, text=t, approved=True) for i, t in
               enumerate(["Heat pumps move heat", "Heat flows from hot to cold"])]
        session.key_points = kps
        session.turns, session.repairs = [], []
        statuses = [["distorted", "retained"], ["distorted", "retained"], ["distorted", "partial"], ["retained", "retained"]]
        for i, uid in enumerate(students):
            turn = Turn(id=new_id(), idx=i, user_id=uid, display_name=f"S{i}", transcript="text")
            turn.changes = [ConceptChange(id=new_id(), key_point_id=kp.id, status=statuses[i][j])
                            for j, kp in enumerate(kps)]
            session.turns.append(turn)
        ai = Turn(id=new_id(), idx=9, user_id=None, display_name="AI", is_ai=True, transcript="x")
        ai.changes = [ConceptChange(id=new_id(), key_point_id=kps[0].id, status="distorted")]
        session.turns.append(ai)
        session.repairs.append(RepairAttempt(id=new_id(), user_id=lecturer_id, kind="group_repair", text="t",
                                             results=[{"key_point_id": kps[0].id, "status": "retained"}],
                                             success=False))
        db.add(session)
        db.add(GameDoc(id=new_id(), kind="duel", data={
            "topic": "Thermodynamics", "points": [], "done": True, "offline": False, "owner": lecturer_id,
            "players": {students[0]: {"name": "S0", "score": 1, "rows": [
                {"id": "p0", "text": "Entropy never decreases", "status": "distorted"}]},
                students[1]: {"name": "S1", "score": 1, "rows": [
                    {"id": "p0", "text": "Entropy never decreases", "status": "retained"}]}}}))
        module = Course(id=new_id(), owner_id=lecturer_id, name="Thermodynamics", join_code=new_id()[:12])
        db.add(module)
        q, other = bank.QUESTIONS[0], bank.QUESTIONS[1]
        for uid in students[:3]:
            db.add(CalibrationAnswer(id=new_id(), user_id=uid, topic=q["topic"], question_id=q["id"],
                                     confidence=90, correct=False, course_id=module.id))
            # Not shared with this lecturer, so it must not appear.
            db.add(CalibrationAnswer(id=new_id(), user_id=uid, topic="Unshared quiz", question_id=other["id"],
                                     confidence=90, correct=False))
            db.add(ConfidenceRecord(id=new_id(), user_id=uid, topic="Unshared practice", source="duel", question="q",
                                    points=[{"text": "Private idea", "wrong": []}], confidence=90, accuracy=0,
                                    course_id="someone-else", offline=False))
        await db.commit()
        return module.id


async def main():
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            P = c.post
            user = lambda n, role="student": P("/api/users", json={"name": n, "role": role})
            u = (await user("U")).json()["id"]
            q = bank.QUESTIONS[0]
            wrong = (q["answer"] + 1) % len(q["choices"])
            for _ in range(3):
                r = await P("/api/calibration/answer", json={"user_id": u, "question_id": q["id"], "choice": wrong,
                                                             "confidence": 100})
            topic = next(t for t in r.json()["report"]["topics"] if t["topic"] == q["topic"])
            check("repeat attempts count once", topic["answered"] == 1 and topic["verdict"] == "collecting")
            check("repeat attempts list the question once", len(topic["confident_errors"]) == 1)
            other = bank.QUESTIONS[1]
            await P("/api/calibration/answer", json={"user_id": u, "question_id": other["id"], "choice": other["answer"],
                                                     "confidence": 40})
            third = bank.QUESTIONS[2]
            r = await P("/api/calibration/answer", json={"user_id": u, "question_id": third["id"], "choice": 0,
                                                         "confidence": 40})
            topic = next(t for t in r.json()["report"]["topics"] if t["topic"] == q["topic"])
            check("three distinct questions unlock a verdict", topic["answered"] == 3 and topic["verdict"] != "collecting")
            latest = await P("/api/calibration/answer", json={"user_id": u, "question_id": q["id"],
                                                              "choice": q["answer"], "confidence": 60})
            topic = next(t for t in latest.json()["report"]["topics"] if t["topic"] == q["topic"])
            check("latest attempt wins", topic["answered"] == 3 and topic["confident_errors"] == [])
            for bad in (True, False, 50.5, "50"):
                r = await P("/api/calibration/answer", json={"user_id": u, "question_id": q["id"], "choice": 0,
                                                             "confidence": bad})
                check(f"confidence {bad!r} rejected", r.status_code == 422)
            r = await P("/api/calibration/answer", json={"user_id": u, "question_id": q["id"], "choice": True,
                                                         "confidence": 50})
            check("boolean choice rejected", r.status_code == 422)

            talk = (await P("/api/socratic", json={"user_id": u, "lesson": "resistor"})).json()
            replies = await asyncio.gather(*[P(f"/api/socratic/{talk['id']}/reply",
                                               json={"user_id": u, "message": f"reply number {i}"}) for i in range(6)])
            stored = (await c.get(f"/api/socratic/{talk['id']}", params={"user_id": u})).json()["messages"]
            accepted = sum(r.status_code == 200 for r in replies)
            check("every accepted reply is stored", sum(m["role"] == "student" for m in stored) == accepted)
            check("roles strictly alternate", all(stored[i]["role"] != stored[i + 1]["role"]
                                                  for i in range(len(stored) - 1)))

            lecturer = (await user("Dr Lee", "educator")).json()["id"]
            students = [(await user(f"Student {i}")).json()["id"] for i in range(4)]
            r = await c.get("/api/lecturer/insights", params={"user_id": students[0]})
            check("students are refused", r.status_code == 403)
            empty = (await c.get("/api/lecturer/insights", params={"user_id": lecturer})).json()
            check("no data yet means no live topics", empty["live"]["topics"] == [] and empty["live"]["recommendation"] is None)
            check("example is always present and labelled", empty["example"]["topics"][0]["students"] == 48)
            module = await seed(lecturer, students)
            data = (await c.get("/api/lecturer/insights", params={"user_id": lecturer})).json()["live"]
            raw = str(data)
            check("no student ids or names leak", not any(s in raw for s in students) and "Student 0" not in raw
                  and "S0" not in raw)
            topic = next(t for t in data["topics"] if t["topic"] == "Thermodynamics")
            check("cohort excludes lecturer and AI", topic["students"] == 4)
            concepts = {c["concept"]: c for c in topic["concepts"]}
            pcts = [c["pct"] for c in topic["concepts"]]
            check("concepts are ranked by share of students", pcts == sorted(pcts, reverse=True))
            check("top concept comes from the shared answers", topic["concepts"][0]["concept"] == "Conservation of energy"
                  and concepts["Heat pumps move heat"]["pct"] == 75)
            check("partial counts as struggling", concepts["Heat flows from hot to cold"]["pct"] == 25)
            check("misconceptions are distinct student concept pairs", topic["misconceptions"] >= 4)
            check("repair rate is a percentage", topic["repair_rate"] is not None and 0 <= topic["repair_rate"] <= 100)
            check("recommendation names the top concept", data["recommendation"]
                  and "conservation of energy" in data["recommendation"]["text"].lower()
                  and data["recommendation"]["source"] == "rules")
            check("sources are counted", data["sources"]["chains"] == 1 and data["sources"]["duels"] == 1)
            check("nothing unshared is counted", "Unshared" not in str(data) and "Private idea" not in str(data))

            async with SessionLocal() as db:
                for sid in students[:3]:
                    db.add(ConfidenceRecord(id=new_id(), user_id=sid, topic="Mechanics", source="duel", question="q",
                                            points=[{"text": "Force changes motion", "wrong": []}], confidence=90,
                                            accuracy=0, offline=False, course_id=module))
                db.add(ConfidenceRecord(id=new_id(), user_id=students[3], topic="Mechanics", source="duel", question="q",
                                        points=[], confidence=90, accuracy=0, offline=True, course_id=module))
                await db.commit()
            more = (await c.get("/api/lecturer/insights", params={"user_id": lecturer})).json()["live"]
            mech = next((t for t in more["topics"] if t["topic"] == "Mechanics"), None)
            check("ratings from games and interviews join the dashboard", mech is not None and mech["students"] == 3
                  and mech["concepts"][0]["pct"] == 100)
            check("offline room ratings stay out", mech is not None and mech["students"] == 3)

            small = (await user("Dr Small", "educator")).json()["id"]
            pair = [(await user(f"Pair {i}")).json()["id"] for i in range(2)]
            await seed(small, pair + pair)
            hidden = (await c.get("/api/lecturer/insights", params={"user_id": small})).json()["live"]
            check("cohorts under the minimum are hidden", all(t["students"] >= hidden["min_cohort"] for t in hidden["topics"]))

asyncio.run(main())
assert not failures, failures
print("OK")
