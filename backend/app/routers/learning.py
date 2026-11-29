from __future__ import annotations

import json
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog, socratic_agent
from ..ai.llm import available_providers
from ..config import settings
from ..db import ConfidenceRecord, Practice, User, get_db, new_id
from ..services import confidence as calibration, voice, xp
from ..services import guided as socratic
from ..wc.judge import parse_key_point
from ..wc.socratic_bank import BY_ID, QUESTIONS
from .common import actor, get_user
from .games import _lock
from .sessions import load as load_session
from .sessions import revealed

router = APIRouter(prefix="/api", tags=["learning"])
HIDDEN = {"partial": "only partly covered", "distorted": "changed in a way that alters the meaning"}


class NewPractice(BaseModel):
    user_id: str
    mode: Literal["check", "tutor"]
    bank_id: str | None = None
    topic: str | None = Field(None, max_length=200)
    fact: str | None = Field(None, max_length=1000)
    record_id: str | None = None
    session_code: str | None = None
    turn_id: str | None = None
    offline: bool = False


class UserRef(BaseModel):
    user_id: str


class Rating(BaseModel):
    user_id: str
    confidence: int = Field(ge=0, le=100, strict=True)


class Said(BaseModel):
    user_id: str
    text: str = Field(min_length=1, max_length=4000)
    via: Literal["text", "voice"] = "text"


def _scope(item: Practice) -> str:
    return item.session_id or f"user:{item.user_id}"


def _attempts(item: Practice) -> int:
    return sum(h["role"] == "student" for h in item.history)


def view(item: Practice) -> dict:
    covered = item.state.get("covered", [])
    over = item.status in ("resolved", "revealed")
    attempts = _attempts(item)
    with datalog.scope(_scope(item), offline=item.offline):
        consented = datalog.cloud_allowed("elevenlabs")
    tutoring = item.mode == "tutor"
    return {
        "id": item.id, "mode": item.mode, "topic": item.topic, "question": item.question, "status": item.status,
        "confidence": item.confidence, "offline": item.offline, "ideas": len(item.points),
        "reached": [item.points[i]["text"] for i in covered],
        "history": item.history, "attempts": attempts,
        "can_reveal": tutoring and item.status == "active" and attempts >= socratic.REVEAL_AFTER,
        "answer": [p["text"] for p in item.points] if tutoring and over else None,
        "result": item.result,
        "consent_scope": "room" if item.session_id else "you",
        "voice": {"configured": socratic_agent.available(), "consented": consented},
    }


async def _load(db: AsyncSession, practice_id: str, user_id: str, mode: str | None = None) -> Practice:
    user_id = await actor(db, user_id)
    item = await db.get(Practice, practice_id, populate_existing=True)
    if item is None or item.user_id != user_id:
        raise HTTPException(404, "Practice question not found")
    if item.offline and datalog.from_agent():
        raise HTTPException(403, "This question comes from an offline-only room, so it isn't shared with the agents")
    if mode and item.mode != mode:
        raise HTTPException(409, f"This is not a {'tutor conversation' if mode == 'tutor' else 'confidence check'}")
    return item


async def _planned(topic: str, user: User, offline: bool, session_id: str | None = None) -> tuple[str, list[dict]]:
    with datalog.scope(session_id or f"user:{user.id}", offline=offline):
        made = await socratic.plan(topic)
    if made is None:
        raise HTTPException(400, "Without an AI provider, add the correct idea for this topic or pick a built-in question")
    return made


def _banked(entry: dict) -> dict:
    return {"topic": entry["topic"], "question": entry["question"], "bank_id": entry["id"],
            "points": [dict(p) for p in entry["points"]]}


async def _source(db: AsyncSession, user: User, body: NewPractice) -> dict:
    if body.record_id:
        record = await db.get(ConfidenceRecord, body.record_id)
        if record is None or record.user_id != user.id:
            raise HTTPException(404, "Result not found")
        if record.offline and datalog.from_agent():
            raise HTTPException(403, "This result comes from an offline-only room, so it isn't shared with the agents")
        points: list[dict]
        question, points = record.question, record.points
        if not points:
            _, points = await _planned(f"{record.topic}. Question: {record.question}", user, record.offline,
                                       record.session_id)
        return {"topic": record.topic, "question": question, "points": points, "bank_id": record.bank_id,
                "offline": record.offline or body.offline, "session_id": record.session_id,
                "source_session": record.source_session}

    if body.session_code:
        session = await load_session(db, body.session_code)
        turn = next((t for t in session.turns if t.id == body.turn_id), None)
        if turn is None:
            raise HTTPException(404, "Turn not found")
        if turn.user_id != user.id:
            raise HTTPException(403, "You can ask for guidance on your own turn")
        if not revealed(session, user.id):
            raise HTTPException(403, "Guidance on your turn opens when the chain finishes")
        missed = {c.key_point_id for c in turn.changes if c.status != "retained"}
        chosen = [k for k in session.key_points if k.id in missed] or list(session.key_points)
        if not chosen:
            raise HTTPException(409, "This room has no key points yet")
        question = (f"In your version of “{session.topic}”, how would you explain what really happens, "
                    "and why?")
        return {"topic": session.topic, "question": question, "session_id": session.id,
                "points": [{"text": k.text, "wrong": k.wrong or []} for k in chosen],
                "offline": session.offline or body.offline}

    if body.bank_id:
        entry = BY_ID.get(body.bank_id)
        if entry is None:
            raise HTTPException(404, "Unknown question")
        return {**_banked(entry), "offline": body.offline}

    topic = (body.topic or "").strip()
    if not topic:
        raise HTTPException(400, "Choose a built-in question or give a topic")
    if body.fact and body.fact.strip():
        parsed = [parse_key_point(line) for line in body.fact.splitlines()]
        points = [{"text": text, "wrong": wrong} for text, wrong in parsed if text][:5]
        if not points:
            raise HTTPException(400, "Write the correct idea as a sentence")
        rooms = [await xp.gap_room(db, user.id, str(p["text"])) for p in points]
        return {"topic": topic, "question": f"How does this work, and why? Topic: {topic}", "points": points,
                "offline": body.offline, "source_session": next((r for r in rooms if r), None)}
    matches = [q for q in QUESTIONS if q["topic"].casefold() == topic.casefold()]
    if matches:
        used = list(await db.scalars(select(Practice.bank_id).where(Practice.user_id == user.id)))
        return {**_banked(min(matches, key=lambda q: used.count(q["id"]))), "offline": body.offline}
    question, points = await _planned(topic, user, body.offline)
    return {"topic": topic, "question": question, "points": points, "offline": body.offline}


@router.get("/confidence")
async def confidence_summary(user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    return await calibration.summary(db, user.id, can_plan=bool(available_providers()))


@router.get("/practice/questions")
async def questions() -> list[dict]:
    return [{"id": q["id"], "topic": q["topic"], "question": q["question"]} for q in QUESTIONS]


@router.post("/practice")
async def new_practice(body: NewPractice, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, body.user_id)
    source = await _source(db, user, body)
    history = [{"role": "tutor", "text": source["question"]}] if body.mode == "tutor" else []
    item = Practice(id=new_id(), user_id=user.id, mode=body.mode, status="active", history=history, state={},
                    **source)
    db.add(item)
    await db.commit()
    return view(item)


@router.get("/practice/{practice_id}")
async def get_practice(practice_id: str, user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    return view(await _load(db, practice_id, user_id))


@router.put("/practice/{practice_id}/confidence")
async def rate(practice_id: str, body: Rating, db: AsyncSession = Depends(get_db)) -> dict:
    async with _lock(practice_id):
        item = await _load(db, practice_id, body.user_id)
        if item.status != "active" or _attempts(item):
            raise HTTPException(409, "Confidence is recorded before the first answer")
        item.confidence = body.confidence
        await db.commit()
    return view(item)


@router.post("/practice/{practice_id}/answer")
async def answer_check(practice_id: str, body: Said, db: AsyncSession = Depends(get_db)) -> dict:
    async with _lock(practice_id):
        item = await _load(db, practice_id, body.user_id, mode="check")
        if item.status != "active":
            raise HTTPException(409, "Already answered")
        if item.confidence is None:
            raise HTTPException(409, "Say how confident you are before answering")
        with datalog.scope(_scope(item), offline=item.offline):
            statuses, marked_by = await socratic.mark(item.topic, item.question, item.points, body.text)
        outcome = await calibration.record(
            db, item.user_id, topic=item.topic, source="check", confidence=item.confidence,
            accuracy=calibration.score(statuses), question=item.question, points=item.points, bank_id=item.bank_id,
            marked_by=marked_by, ref_id=item.id, session_id=item.session_id, offline=item.offline,
            statuses=statuses, answer=body.text, source_session=item.source_session)
        item.history = [{"role": "student", "text": body.text, "via": body.via}]
        item.state = {"covered": [i for i, s in enumerate(statuses) if s == "retained"]}
        item.status = "answered"
        item.result = {**(outcome or {}), "marked_by": marked_by, "rows": [
            {"status": s, "point": p["text"] if s == "retained"
             else f"Idea {i}: {HIDDEN.get(s, 'not covered yet')}"}
            for i, (p, s) in enumerate(zip(item.points, statuses), 1)]}
        await db.commit()
    return view(item)


@router.post("/practice/{practice_id}/reply")
async def reply(practice_id: str, body: Said, db: AsyncSession = Depends(get_db)) -> dict:
    async with _lock(practice_id):
        item = await _load(db, practice_id, body.user_id, mode="tutor")
        if item.status != "active":
            raise HTTPException(409, "This conversation has finished")
        if _attempts(item) >= socratic.MAX_ATTEMPTS:
            raise HTTPException(409, "This conversation is long enough. Start a fresh question")
        with datalog.scope(_scope(item), offline=item.offline):
            if not _attempts(item):
                statuses, marked_by = await socratic.mark(item.topic, item.question, item.points, body.text)
                outcome = await calibration.record(
                    db, item.user_id, topic=item.topic, source="socratic", confidence=item.confidence,
                    accuracy=calibration.score(statuses), question=item.question, points=item.points,
                    bank_id=item.bank_id, marked_by=marked_by, ref_id=item.id, session_id=item.session_id,
                    offline=item.offline, once=True, statuses=statuses, answer=body.text,
                    source_session=item.source_session)
                if outcome:
                    item.result = {**outcome, "marked_by": marked_by}
            text, state, tutor = await socratic.next_turn(
                item.topic, item.question, item.points, item.state, item.history, body.text)
        item.history = [*item.history, {"role": "student", "text": body.text, "via": body.via},
                        {"role": "tutor", "text": text, "by": tutor}]
        item.state = state
        if len(state["covered"]) == len(item.points):
            item.status = "resolved"
        await db.commit()
    return view(item)


@router.post("/practice/{practice_id}/reveal")
async def reveal(practice_id: str, body: UserRef, db: AsyncSession = Depends(get_db)) -> dict:
    async with _lock(practice_id):
        item = await _load(db, practice_id, body.user_id, mode="tutor")
        if item.status != "active":
            raise HTTPException(409, "This conversation has finished")
        if _attempts(item) < socratic.REVEAL_AFTER:
            raise HTTPException(409, f"Try {socratic.REVEAL_AFTER} answers first, then you can ask to see the idea")
        ideas = " ".join(f"{p['text'].rstrip('.')}." for p in item.points)
        item.history = [*item.history, {"role": "tutor", "text": f"Here is what we were working towards. {ideas}"}]
        item.status = "revealed"
        await db.commit()
    return view(item)


@router.post("/practice/{practice_id}/voice")
async def start_voice(practice_id: str, body: UserRef, db: AsyncSession = Depends(get_db)) -> dict:
    item = await _load(db, practice_id, body.user_id, mode="tutor")
    if item.status != "active":
        raise HTTPException(409, "This conversation has finished")
    if item.offline:
        raise HTTPException(409, "This question is offline only, so type your answers instead")
    if settings.offline_only:
        raise HTTPException(503, "Offline only mode is on")
    if not socratic_agent.available():
        raise HTTPException(503, "The voice tutor isn't set up. Run python -m app.socratic_agent, then restart")
    user = await db.get(User, item.user_id)
    last = next((h["text"] for h in reversed(item.history) if h["role"] == "tutor"), item.question)
    variables = {"student_name": user.name if user else "there", "topic": item.topic, "opening_question": last}
    with datalog.scope(_scope(item)):
        if not datalog.cloud_allowed("elevenlabs"):
            raise HTTPException(403, "Cloud consent for ElevenLabs is required before the voice tutor can connect")
        try:
            url = await voice.signed_url(socratic_agent.agent_id() or "", "Socratic voice tutor",
                                         len(json.dumps(variables).encode()))
        except voice.VoiceUnavailable as e:
            raise HTTPException(503, str(e)) from e
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise HTTPException(502, f"ElevenLabs error: {type(e).__name__}") from e
    return {"signed_url": url, "variables": variables}
