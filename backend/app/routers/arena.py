from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..db import Challenge, get_db
from ..services import confidence as calibration, detective, xp
from .common import actor, get_user
from .games import _lock

router = APIRouter(prefix="/api", tags=["arena"])


FACT_LIMIT = 1000
ANSWER_LIMIT = 4000


class NewDetective(BaseModel):
    user_id: str
    topic: str | None = Field(None, max_length=200)
    fact: str | None = Field(None, max_length=FACT_LIMIT)


class DetectiveAnswer(BaseModel):
    user_id: str
    answer: str = Field(max_length=ANSWER_LIMIT)
    confidence: int | None = Field(None, ge=0, le=100, strict=True)


@router.get("/leaderboard")
async def get_leaderboard(scope: Literal["individual", "group"] = "individual",
                          days: int = Query(7, ge=1, le=3650),
                          db: AsyncSession = Depends(get_db)) -> list[dict]:
    return await xp.leaderboard(db, scope, days)


@router.post("/challenges/detective")
async def new_detective_case(body: NewDetective, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, body.user_id)
    topic, fact, offline = body.topic, body.fact, False
    if not fact:
        gaps = await xp.knowledge_gaps(db, user.id, limit=1)
        if not gaps:
            raise HTTPException(400, "There are no gaps to practise yet: you have no lost or distorted ideas from turns of your own "
                                     "(a guide only sets the lecture and has no turns). Give a topic and a fact, or take a turn in a chain first")
        topic, fact, offline = gaps[0]["topic"], gaps[0]["key_point"], gaps[0]["offline"]
    with datalog.scope(f"user:{user.id}", offline=offline):
        planted, explanation = await detective.new_case(topic or "General", fact)
    case = Challenge(user_id=user.id, kind="detective", topic=topic or "General", source_fact=fact,
                     planted_statement=planted, error_explanation=explanation, offline=offline,
                     source_session=await xp.gap_room(db, user.id, fact))
    db.add(case)
    await db.commit()
    return {"id": case.id, "topic": case.topic, "statement": planted,
            "prompt": "Find the error, explain why it is wrong, and correct it."}


@router.post("/challenges/{challenge_id}/answer")
async def answer_detective_case(challenge_id: str, body: DetectiveAnswer, db: AsyncSession = Depends(get_db)) -> dict:
    body.user_id = await actor(db, body.user_id)
    async with _lock(f"case:{challenge_id}"):
        case = await db.get(Challenge, challenge_id)
        if case is None or case.user_id != body.user_id:
            raise HTTPException(404, "Challenge not found")
        if case.offline and datalog.from_agent():
            raise HTTPException(
                403, "This case comes from an offline-only room, so it isn't shared with the cloud agents")
        if case.result is not None:
            raise HTTPException(409, "Already answered")
        with datalog.scope(f"user:{body.user_id}", offline=case.offline):
            verdict = await detective.judge(case.topic, case.source_fact, case.planted_statement,
                                            case.error_explanation, body.answer)
            marked_by = verdict.pop("marked_by", "rules")
        case.answer, case.result = body.answer, verdict
        accuracy = 50.0 * (bool(verdict["found_error"]) + bool(verdict["explained_correctly"]))
        outcome = await calibration.record(
            db, body.user_id, topic=case.topic, source="detective", confidence=body.confidence, accuracy=accuracy,
            question=f"Someone claims \u201c{case.planted_statement}\u201d What is wrong with that, and what really happens?",
            points=[{"text": case.source_fact}], marked_by=marked_by, ref_id=case.id, offline=case.offline,
            source_session=case.source_session, statuses=["retained" if accuracy == 100 else "partial" if accuracy else "omitted"], answer=body.answer)
        awarded = []
        if verdict["found_error"] and verdict["explained_correctly"]:
            awarded = await xp.award(db, body.user_id, "daily_challenge", ref_id=case.id)
        await db.commit()
        return {**verdict, "error_explanation": case.error_explanation, "correct_fact": case.source_fact,
                "calibration": outcome, "xp_awarded": [{"kind": e.kind, "points": e.points} for e in awarded]}
