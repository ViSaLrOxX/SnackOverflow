from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import CalibrationAnswer
from ..wc import calibration_bank as bank

MIN_ANSWERS = 3
GAP = 20
CONFIDENT = 70
WEAK = 50

LESSON_FOR_TOPIC = {"Thermodynamics": "thermo", "Electronics": "resistor", "Mechanics": "inertia"}


def latest_per_question(rows, question_index: int = 3):
    latest = {}
    for row in rows:
        latest[row[question_index]] = row
    return list(latest.values())


def classify(confidence: float, accuracy: float) -> dict:
    gap = round(confidence - accuracy)
    if confidence >= CONFIDENT and accuracy <= WEAK:
        verdict = "misconception_risk"
        message = ("High confidence with low accuracy. This can indicate a misconception, so it deserves "
                   "targeted revision rather than more of the same practice.")
    elif gap >= GAP:
        verdict = "overconfident"
        message = "Confidence is running ahead of what the answers show. Check the answers you were sure about."
    elif gap <= -GAP:
        verdict = "underconfident"
        message = "You know more than you think. Your answers are stronger than your confidence."
    else:
        verdict = "calibrated"
        message = "Confidence and accuracy are close together, which is what well-calibrated understanding looks like."
    return {"verdict": verdict, "gap": gap, "message": message}


def summarise(topic: str, rows: list[tuple[int, bool, str]]) -> dict:
    count = len(rows)
    confidence = round(sum(r[0] for r in rows) / count) if count else 0
    accuracy = round(100 * sum(1 for r in rows if r[1]) / count) if count else 0
    item = {"topic": topic, "answered": count, "confidence": confidence, "accuracy": accuracy,
            "lesson": LESSON_FOR_TOPIC.get(topic)}
    if count < MIN_ANSWERS:
        item.update(verdict="collecting", gap=None,
                    message=f"Answer {MIN_ANSWERS - count} more to get a reading for this topic.")
    else:
        item.update(classify(confidence, accuracy))
    item["confident_errors"] = [bank.BY_ID[q]["question"] for c, ok, q in rows
                                if not ok and c >= CONFIDENT and q in bank.BY_ID][:5]
    return item


async def report(db: AsyncSession, user_id: str) -> dict:
    rows = (await db.execute(
        select(CalibrationAnswer.topic, CalibrationAnswer.confidence, CalibrationAnswer.correct,
               CalibrationAnswer.question_id)
        .where(CalibrationAnswer.user_id == user_id)
        .order_by(CalibrationAnswer.created_at))).all()
    grouped: dict[str, list[tuple[int, bool, str]]] = {}
    for topic, confidence, correct, question_id in latest_per_question(rows):
        grouped.setdefault(topic, []).append((confidence, bool(correct), question_id))
    topics = [summarise(t, grouped[t]) for t in bank.TOPICS if t in grouped]
    return {"topics": topics, "answered": sum(len(v) for v in grouped.values())}


def example() -> list[dict]:
    return [{**e, **classify(e["confidence"], e["accuracy"]), "lesson": LESSON_FOR_TOPIC.get(e["topic"])}
            for e in bank.EXAMPLE]
