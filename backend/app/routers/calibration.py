from __future__ import annotations

import random

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import CalibrationAnswer, get_db, new_id
from ..services import calibration
from ..services.confidence import sharing_with
from ..wc import calibration_bank as bank
from .common import get_user

router = APIRouter(prefix="/api/calibration", tags=["calibration"])


class Answer(BaseModel):
    user_id: str
    question_id: str
    choice: int = Field(ge=0, le=3, strict=True)
    confidence: int = Field(ge=0, le=100, strict=True)


@router.get("/topics")
async def topics() -> dict:
    return {"topics": bank.TOPICS, "example": calibration.example()}


@router.get("/questions")
async def questions(topic: str | None = None, user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    if topic is not None and topic not in bank.TOPICS:
        raise HTTPException(404, "Unknown topic")
    seen = set(await db.scalars(select(CalibrationAnswer.question_id).where(CalibrationAnswer.user_id == user.id)))
    pool = [q for q in bank.QUESTIONS if topic is None or q["topic"] == topic]
    fresh = [q for q in pool if q["id"] not in seen] or pool
    random.shuffle(fresh)
    return {"questions": [bank.public(q) for q in fresh]}


@router.post("/answer")
async def answer(body: Answer, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, body.user_id)
    question = bank.BY_ID.get(body.question_id)
    if question is None:
        raise HTTPException(404, "Unknown question")
    if body.choice >= len(question["choices"]):
        raise HTTPException(422, "choice is out of range")
    correct = body.choice == question["answer"]
    db.add(CalibrationAnswer(id=new_id(), user_id=user.id, topic=question["topic"], question_id=question["id"],
                             confidence=body.confidence, correct=correct,
                             course_id=await sharing_with(db, user.id)))
    await db.commit()
    surprise = (body.confidence >= calibration.CONFIDENT and not correct)
    return {"correct": correct, "correct_choice": question["answer"], "explanation": question["explanation"],
            "confident_error": surprise,
            "report": await calibration.report(db, user.id)}


@router.get("/report")
async def report(user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    return await calibration.report(db, user.id)


@router.delete("/answers")
async def reset(user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    rows = await db.scalars(select(CalibrationAnswer).where(CalibrationAnswer.user_id == user.id))
    for row in rows:
        await db.delete(row)
    await db.commit()
    return {"cleared": True}
