from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..db import ConfidenceRecord, CourseMember, new_id, now
from ..wc import judge

GAP = 15
HIGH_CONFIDENCE = 70
LOW_ACCURACY = 60
RECENT = 5
WEIGHTS = {"retained": 1.0, "partial": 0.5, "omitted": 0.0, "distorted": 0.0}


def score(statuses: list[str]) -> float:
    return round(100 * sum(WEIGHTS[s] for s in statuses) / len(statuses), 1) if statuses else 0.0


def compare(confidence: float, accuracy: float) -> str:
    gap = confidence - accuracy
    if gap >= GAP:
        return "overconfident"
    return "underconfident" if gap <= -GAP else "calibrated"


def needs_revision(confidence: float, accuracy: float) -> bool:
    return confidence >= HIGH_CONFIDENCE and accuracy < LOW_ACCURACY


def view(confidence: float, accuracy: float) -> dict:
    return {"confidence": round(confidence), "accuracy": round(accuracy), "gap": round(confidence - accuracy),
            "calibration": compare(confidence, accuracy), "revise": needs_revision(confidence, accuracy)}


async def sharing_with(db: AsyncSession, user_id: str) -> str | None:
    return await db.scalar(select(CourseMember.course_id).where(
        CourseMember.user_id == user_id, CourseMember.current.is_(True)).limit(1))


def _results(points: list[dict], statuses: list[str] | None, answer: str) -> list[dict] | None:
    if not statuses or len(statuses) != len(points):
        return None
    return [{"status": status,
             "claim": next((w for w in point.get("wrong") or [] if judge.wrong_present(answer, w)), None)
             if status == "distorted" else None}
            for point, status in zip(points, statuses)]


async def record(db: AsyncSession, user_id: str, *, topic: str, source: str, confidence: int | None, accuracy: float,
                 question: str = "", points: list[dict] | None = None, bank_id: str | None = None,
                 marked_by: str = "rules", ref_id: str | None = None, session_id: str | None = None,
                 offline: bool = False, once: bool = False, statuses: list[str] | None = None,
                 answer: str = "", source_session: str | None = None) -> dict | None:
    if once and ref_id:
        earlier = await db.scalar(select(ConfidenceRecord.id).where(
            ConfidenceRecord.user_id == user_id, ConfidenceRecord.source == source,
            ConfidenceRecord.ref_id == ref_id).limit(1))
        if earlier:
            return None
    course_id = await sharing_with(db, user_id)
    name = topic.strip()[:200] or "General"
    if confidence is None and not course_id:
        if once and ref_id:
            db.add(ConfidenceRecord(id=new_id(), user_id=user_id, topic=name, source=source,
                                    confidence=-1, accuracy=accuracy, ref_id=ref_id, offline=offline))
        return None
    row = ConfidenceRecord(
        id=new_id(), user_id=user_id, topic=name, source=source, question=question, points=points or [],
        bank_id=bank_id, confidence=-1 if confidence is None else confidence, accuracy=accuracy,
        marked_by=marked_by, ref_id=ref_id, session_id=session_id, offline=offline, course_id=course_id,
        source_session=source_session,
        statuses=_results(points or [], statuses, answer) if course_id else None, created_at=now())
    db.add(row)
    return None if confidence is None else {**view(confidence, accuracy), "record_id": row.id}


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


async def summary(db: AsyncSession, user_id: str, can_plan: bool = False) -> dict:
    rows = list(await db.scalars(
        select(ConfidenceRecord)
        .where(ConfidenceRecord.user_id == user_id, ConfidenceRecord.confidence >= 0)
        .order_by(ConfidenceRecord.created_at)))
    if datalog.from_agent():
        rows = [r for r in rows if not r.offline]

    grouped: dict[str, list[ConfidenceRecord]] = {}
    latest: dict[tuple[str, str], ConfidenceRecord] = {}
    for r in rows:
        grouped.setdefault(r.topic.casefold(), []).append(r)
        latest[(r.topic.casefold(), r.question)] = r

    revision = [
        {"record_id": r.id, "topic": r.topic, "question": r.question, "source": r.source, "at": r.created_at.isoformat(),
         "can_tutor": bool(r.points) or (can_plan and not r.offline), **view(r.confidence, r.accuracy)}
        for r in sorted(latest.values(), key=lambda r: r.created_at, reverse=True)
        if needs_revision(r.confidence, r.accuracy)]
    flagged = {item["topic"].casefold() for item in revision}

    topics = []
    for key, items in grouped.items():
        recent = items[-RECENT:]
        entry = view(_mean([r.confidence for r in recent]), _mean([r.accuracy for r in recent]))
        entry["revise"] = entry["revise"] or key in flagged
        topics.append({"topic": items[-1].topic, "answers": len(items), "counted": len(recent), **entry})
    topics.sort(key=lambda t: (not t["revise"], -t["gap"], t["topic"].casefold()))

    overall = None
    if rows:
        overall = {"answers": len(rows),
                   **view(_mean([r.confidence for r in rows]), _mean([r.accuracy for r in rows]))}
    return {"topics": topics, "revision": revision[:10], "overall": overall,
            "rules": {"gap": GAP, "high_confidence": HIGH_CONFIDENCE, "low_accuracy": LOW_ACCURACY, "recent": RECENT}}
