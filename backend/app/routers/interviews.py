from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..db import Interview, InterviewTurn, get_db, new_id
from ..services import interview as engine, storage
from ..services import confidence as calibration, xp
from .common import actor, get_user, read_input
from .games import _lock

router = APIRouter(prefix="/api/interviews", tags=["interviews"])
SCORED_MODES = ("technical", "viva")


class StartInterview(BaseModel):
    user_id: str
    mode: Literal["technical", "behavioural", "graduate", "viva"] = "technical"
    topic: str | None = Field(None, max_length=200)
    target_gap: str | None = Field(None, max_length=1000)
    pressure: bool = False


class UserRef(BaseModel):
    user_id: str


def view(iv: Interview) -> dict:
    return {"id": iv.id, "mode": iv.mode, "topic": iv.topic, "target_gap": iv.target_gap,
            "pressure": iv.pressure, "offline": iv.offline, "status": iv.status, "summary": iv.summary,
            "turns": [{"index": t.idx, "question": t.question, "answer": t.answer, "feedback": t.feedback}
                      for t in iv.turns]}


async def load(db: AsyncSession, interview_id: str, user_id: str) -> Interview:
    user_id = await actor(db, user_id)
    iv = await db.get(Interview, interview_id)
    if iv is None or iv.user_id != user_id:
        raise HTTPException(404, "Interview not found")
    if iv.offline and datalog.from_agent():
        raise HTTPException(403, "This interview comes from an offline-only room, so it isn't shared with the agents")
    return iv


@router.post("")
async def start(body: StartInterview, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, body.user_id)
    topic, gap, offline = (body.topic or "").strip(), body.target_gap, False
    if not topic and not gap:
        gaps = await xp.knowledge_gaps(db, user.id, limit=1)
        if gaps:
            topic, gap, offline = gaps[0]["topic"], gaps[0]["key_point"], gaps[0]["offline"]
    iv = Interview(id=new_id(), user_id=user.id, mode=body.mode, topic=topic or "your degree subject",
                   target_gap=gap, pressure=body.pressure, offline=offline,
                   source_session=await xp.gap_room(db, user.id, gap))
    iv.turns = []
    with datalog.scope(f"user:{iv.user_id}", offline=offline):
        iv.turns.append(InterviewTurn(id=new_id(), idx=0, question=await engine.next_question(iv)))
    db.add(iv)
    await db.commit()
    return view(iv)


@router.post("/{interview_id}/answer")
async def answer(interview_id: str, user_id: str = Form(...), text: str | None = Form(None),
                 audio: UploadFile | None = File(None), consent: bool = Form(False),
                 confidence: int | None = Form(None, ge=0, le=100), db: AsyncSession = Depends(get_db)) -> dict:
    async with _lock(f"interview:{interview_id}"):
        iv = await load(db, interview_id, user_id)
        if iv.status != "active":
            raise HTTPException(409, "Interview has ended")
        current = iv.turns[-1]
        try:
            with datalog.scope(f"user:{iv.user_id}", offline=iv.offline):
                spoken = await read_input(f"interview-{iv.id}", text, audio, consent, keep_audio=False)
                current.answer = spoken.text
                current.feedback = await engine.feedback(iv, current.question, spoken.text)
                iv.turns.append(InterviewTurn(id=new_id(), idx=len(iv.turns), question=await engine.next_question(iv)))
        finally:
            storage.delete_session_files(f"interview-{iv.id}")
        outcome = None
        if iv.mode in SCORED_MODES:
            topic = "Interview practice" if iv.topic == engine.NO_TOPIC else iv.topic
            outcome = await calibration.record(
                db, iv.user_id, topic=topic, source="interview", confidence=confidence,
                accuracy=25.0 * (current.feedback["technical_accuracy"] - 1), question=current.question,
                marked_by=current.feedback.get("marked_by", "rules"), ref_id=current.id, offline=iv.offline,
                source_session=iv.source_session)
        await db.commit()
        return {"feedback": current.feedback, "next_question": iv.turns[-1].question, "calibration": outcome}


class SetPressure(BaseModel):
    user_id: str
    pressure: bool


@router.patch("/{interview_id}")
async def set_pressure(interview_id: str, body: SetPressure, db: AsyncSession = Depends(get_db)) -> dict:
    async with _lock(f"interview:{interview_id}"):
        iv = await load(db, interview_id, body.user_id)
        iv.pressure = body.pressure
        await db.commit()
        return view(iv)


@router.post("/{interview_id}/end")
async def end(interview_id: str, body: UserRef, db: AsyncSession = Depends(get_db)) -> dict:
    async with _lock(f"interview:{interview_id}"):
        iv = await load(db, interview_id, body.user_id)
        answered = [t for t in iv.turns if t.feedback]
        if iv.turns and not iv.turns[-1].answer:
            iv.turns.remove(iv.turns[-1])
        avg = round(sum(engine.average_score(t.feedback or {}) for t in answered) / len(answered), 2) if answered else None

        awarded = []
        if iv.status == "active" and answered:
            awarded += await xp.award(db, iv.user_id, "mock_interview", ref_id=iv.id)
            previous = await db.scalars(select(Interview).where(
                Interview.user_id == iv.user_id, Interview.status == "complete", Interview.id != iv.id)
                .order_by(Interview.created_at.desc()).limit(1))
            prev = previous.first()
            if prev and prev.summary and avg is not None and avg > (prev.summary.get("average_score") or 0):
                awarded += await xp.award(db, iv.user_id, "improvement", ref_id=iv.id)

        storage.delete_session_files(f"interview-{iv.id}")
        iv.status = "complete"
        iv.summary = {
            "average_score": avg,
            "questions_answered": len(answered),
            "improvements": sorted({i for t in answered for i in (t.feedback or {}).get("improvements", [])})[:5],
            "note": "Formative practice feedback, not a prediction of hiring outcomes.",
        }
        await db.commit()
        return {**view(iv), "xp_awarded": [{"kind": e.kind, "points": e.points} for e in awarded]}
