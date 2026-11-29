from __future__ import annotations

from typing import Any
from collections import Counter, defaultdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..ai.llm import structured
from ..ai.schemas import TeachingNote
from ..db import CalibrationAnswer, ChainSession, ConfidenceRecord, GameDoc, User
from ..wc import calibration_bank as bank
from . import calibration, courses

MIN_COHORT = 3
TOP_CONCEPTS = 8
KIND = {"retained": "ok", "partial": "gap", "omitted": "gap", "distorted": "misc"}

EXAMPLE = {
    "topics": [{
        "topic": "Thermodynamics", "students": 48, "misconceptions": 12, "repaired": 10, "repair_rate": 83,
        "concepts": [
            {"concept": "Heat transfer vs generation", "pct": 68, "students": 48},
            {"concept": "Coefficient of performance", "pct": 54, "students": 48},
            {"concept": "Entropy", "pct": 42, "students": 48},
            {"concept": "Conservation of energy", "pct": 18, "students": 48},
        ],
    }],
    "recommendation": {
        "text": "Revisit the distinction between thermal energy transfer and generation during the next lecture.",
        "source": "example",
    },
}


def _key(text: str) -> str:
    return " ".join(text.lower().split())


class Events:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str, datetime, str]] = []
        self.labels: dict[tuple[str, str], str] = {}
        self.topics: dict[str, str] = {}
        self.group_repaired: set[tuple[str, str]] = set()

    def add(self, student: str, topic: str, concept: str, at: datetime, kind: str) -> None:
        tk, ck = _key(topic), _key(concept)
        self.topics.setdefault(tk, topic.strip())
        self.labels.setdefault((tk, ck), concept.strip())
        self.rows.append((student, tk, ck, at, kind))


async def _collect(db: AsyncSession, lecturer_id: str, modules: list[str],
                   cloud_only: bool = False) -> tuple[Events, set[str], dict[str, int]]:
    events = Events()
    cohort: set[str] = set()
    sources = {"chains": 0, "duels": 0, "boss": 0, "answers": 0}
    skip_offline = cloud_only or datalog.from_agent()

    sessions = (await db.scalars(select(ChainSession).where(ChainSession.owner_id == lecturer_id))).all()
    owned = {s.id: s for s in sessions}
    for session in sessions:
        if session.offline and skip_offline:
            continue
        texts = {kp.id: kp.text for kp in session.key_points}
        used = False
        for turn in session.turns:
            if turn.is_ai or not turn.user_id or turn.user_id == lecturer_id:
                continue
            for change in turn.changes:
                if change.key_point_id in texts:
                    events.add(turn.user_id, session.topic, texts[change.key_point_id], turn.created_at,
                               KIND.get(change.status, "gap"))
                    cohort.add(turn.user_id)
                    used = True
        if used:
            sources["chains"] += 1
            if session.repairs:
                for result in session.repairs[-1].results or []:
                    if result.get("status") == "retained" and result.get("key_point_id") in texts:
                        events.group_repaired.add((_key(session.topic), _key(texts[result["key_point_id"]])))

    docs = (await db.scalars(select(GameDoc).order_by(GameDoc.created_at))).all()
    for doc in docs:
        d = doc.data
        if skip_offline and (d.get("offline") or (d.get("session") in owned and owned[d["session"]].offline)):
            continue
        if doc.kind == "duel" and d.get("owner") == lecturer_id and d.get("done"):
            for uid, player in d["players"].items():
                if uid == lecturer_id:
                    continue
                cohort.add(uid)
                for row in player["rows"]:
                    events.add(uid, d["topic"], row["text"], doc.created_at, KIND.get(row["status"], "gap"))
            sources["duels"] += 1
        elif doc.kind == "boss" and d.get("session") in owned:
            session = owned[d["session"]]
            taken = Counter(p["name"] for p in d["players"])
            only = {p["name"]: p["id"] for p in d["players"] if taken[p["name"]] == 1}
            texts = {p["id"]: p["text"] for p in d["points"]}
            for p in d["players"]:
                if p["id"] != lecturer_id:
                    cohort.add(p["id"])
            for turn in d["turns"]:
                uid = turn.get("player_id") or only.get(turn["player"])
                if uid and uid != lecturer_id:
                    for text in turn["hit"]:
                        events.add(uid, session.topic, text, doc.created_at, "ok")
            sources["boss"] += 1

    if cohort:
        rows = (await db.execute(
            select(CalibrationAnswer.user_id, CalibrationAnswer.topic, CalibrationAnswer.question_id,
                   CalibrationAnswer.confidence, CalibrationAnswer.correct, CalibrationAnswer.created_at)
            .where(CalibrationAnswer.user_id.in_(cohort), CalibrationAnswer.course_id.in_(modules))
            .order_by(CalibrationAnswer.created_at))).all()
        latest = {(r[0], r[2]): r for r in rows}
        for uid, topic, qid, confidence, correct, at in latest.values():
            question = bank.BY_ID.get(qid)
            if question is None:
                continue
            if correct:
                kind = "ok"
            elif confidence >= calibration.CONFIDENT:
                kind = "misc"
            else:
                kind = "gap"
            events.add(uid, topic, question["concept"], at, kind)
            sources["answers"] += 1
        for record in await _rated(db, cohort, modules):
            if record.accuracy > calibration.WEAK:
                kind = "ok"
            elif record.confidence >= calibration.CONFIDENT:
                kind = "misc"
            else:
                kind = "gap"
            concept = record.points[0]["text"] if record.points else record.topic
            events.add(record.user_id, record.topic, concept, record.created_at, kind)
            sources["answers"] += 1
    return events, cohort, sources


async def _rated(db: AsyncSession, cohort: set[str], modules: list[str]) -> list[ConfidenceRecord]:
    rows = (await db.scalars(
        select(ConfidenceRecord)
        .where(ConfidenceRecord.user_id.in_(cohort), ConfidenceRecord.confidence >= 0,
               ConfidenceRecord.course_id.in_(modules), ConfidenceRecord.offline.is_(False))
        .order_by(ConfidenceRecord.created_at))).all()
    latest = {(r.user_id, r.bank_id or r.question or r.ref_id): r for r in rows}
    return list(latest.values())


async def _calibration_by_topic(db: AsyncSession, cohort: set[str], modules: list[str]) -> dict[str, dict]:
    if not cohort:
        return {}
    rows = (await db.execute(
        select(CalibrationAnswer.topic, CalibrationAnswer.user_id, CalibrationAnswer.confidence,
               CalibrationAnswer.correct, CalibrationAnswer.question_id)
        .where(CalibrationAnswer.user_id.in_(cohort), CalibrationAnswer.course_id.in_(modules))
        .order_by(CalibrationAnswer.created_at))).all()
    latest = {(r[1], r[4]): r for r in rows}
    grouped: dict[str, list] = defaultdict(list)
    for topic, uid, confidence, correct, _ in latest.values():
        grouped[topic].append((uid, confidence, correct))
    for record in await _rated(db, cohort, modules):
        grouped[record.topic].append((record.user_id, record.confidence, record.accuracy > calibration.WEAK))
    out = {}
    for topic, items in grouped.items():
        if len({u for u, _, _ in items}) < MIN_COHORT:
            continue
        confidence = round(sum(c for _, c, _ in items) / len(items))
        accuracy = round(100 * sum(1 for _, _, ok in items if ok) / len(items))
        out[_key(topic)] = {"confidence": confidence, "accuracy": accuracy, **calibration.classify(confidence, accuracy)}
    return out


def _aggregate(events: Events) -> list[dict]:
    by_topic: dict[str, dict[str, dict[str, list]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for student, tk, ck, at, kind in events.rows:
        by_topic[tk][ck][student].append((at, kind))
    topics: list[dict[str, Any]] = []
    for tk, concepts in by_topic.items():
        students = {s for per in concepts.values() for s in per}
        if len(students) < MIN_COHORT:
            continue
        misconceptions = repaired = 0
        listed: list[dict[str, Any]] = []
        for ck, per in concepts.items():
            struggling = 0
            for timeline in per.values():
                timeline.sort(key=lambda e: e[0])
                kinds = [k for _, k in timeline]
                if any(k != "ok" for k in kinds):
                    struggling += 1
                if "misc" in kinds:
                    misconceptions += 1
                    first = kinds.index("misc")
                    if "ok" in kinds[first + 1:] or (tk, ck) in events.group_repaired:
                        repaired += 1
            if len(per) >= MIN_COHORT:
                listed.append({"concept": events.labels[(tk, ck)], "pct": round(100 * struggling / len(per)),
                               "students": len(per)})
        listed.sort(key=lambda c: (-c["pct"], c["concept"]))
        topics.append({"topic": events.topics[tk], "students": len(students), "misconceptions": misconceptions,
                       "repaired": repaired,
                       "repair_rate": round(100 * repaired / misconceptions) if misconceptions else None,
                       "concepts": listed, "_key": tk})
    topics.sort(key=lambda t: (-t["misconceptions"], t["topic"]))
    return topics


def _rules_text(top: dict, topic: dict, reading: dict | None) -> str:
    text = (f"Revisit {top['concept'].rstrip('.?').lower()} during the next lecture: "
            f"{top['pct']}% of the {top['students']} students in {topic['topic']} got it wrong at some point.")
    if reading and reading["verdict"] in ("misconception_risk", "overconfident"):
        text += (" The class is more confident than its answers justify, so ask students to explain it back "
                 "before moving on and point them to the Socratic tutor for this topic.")
    elif topic["repair_rate"] is not None and topic["repair_rate"] < 60:
        text += " Fewer than 60% of the misconceptions were repaired, so plan time to work through them."
    return text


def _pick(topics: list[dict], readings: dict[str, dict]) -> dict | None:
    ranked = [(c, t) for t in topics for c in t["concepts"] if c["pct"] > 0]
    if not ranked:
        return None
    top, topic = max(ranked, key=lambda p: (p[0]["pct"], p[1]["misconceptions"]))
    return {"text": _rules_text(top, topic, readings.get(topic["_key"])), "source": "rules",
            "topic": topic["topic"], "concept": top["concept"]}


async def _recommend(topics: list[dict], readings: dict[str, dict], shareable: list[dict],
                     shared_readings: dict[str, dict]) -> dict | None:
    """The model only ever sees the `shareable` figures, which leave out offline rooms and offline games."""
    draft = _pick(shareable, shared_readings)
    if draft:
        summary = "\n".join(
            f"{t['topic']}: {t['students']} students, {t['misconceptions']} misconceptions, repair rate "
            f"{t['repair_rate'] if t['repair_rate'] is not None else 'unknown'}%; "
            + "; ".join(f"{c['concept']} {c['pct']}%" for c in t["concepts"][:4]) for t in shareable)
        note, _ = await structured(
            "interview",
            "You advise a university lecturer from class-level numbers only. Give one or two sentences on what to "
            "revisit in the next lecture. Never mention or guess individual students.",
            f"CLASS RESULTS:\n{summary}\nDRAFT ADVICE: {draft['text']}", TeachingNote)
        if note and note.advice.strip():
            return {**draft, "text": note.advice.strip(), "source": "ai"}
    return _pick(topics, readings)


async def build(db: AsyncSession, lecturer: User) -> dict:
    with datalog.scope(f"user:{lecturer.id}"):
        modules = [c.id for c in await courses.owned(db, lecturer.id)]
        events, cohort, sources = await _collect(db, lecturer.id, modules)
        topics = _aggregate(events)
        shared_events, shared_cohort, _ = await _collect(db, lecturer.id, modules, cloud_only=True)
        readings = await _calibration_by_topic(db, cohort, modules)
        for t in topics:
            reading = readings.get(t["_key"])
            if reading:
                t["calibration"] = reading
        recommendation = await _recommend(topics, readings, _aggregate(shared_events),
                                          await _calibration_by_topic(db, shared_cohort, modules))
        for t in topics:
            t.pop("_key")
    misunderstood = sorted(
        ({"topic": t["topic"], **c} for t in topics for c in t["concepts"] if c["pct"] > 0),
        key=lambda c: (-c["pct"], c["topic"], c["concept"]))[:TOP_CONCEPTS]
    return {"live": {"topics": topics, "misunderstood": misunderstood, "recommendation": recommendation,
                     "students": len(cohort), "sources": sources, "min_cohort": MIN_COHORT},
            "example": EXAMPLE}
