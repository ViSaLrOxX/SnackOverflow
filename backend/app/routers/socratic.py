from __future__ import annotations

import asyncio
from weakref import WeakValueDictionary

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db import SocraticTalk, get_db, new_id
from ..services import socratic, voice
from ..services.realtime import named_lock
from ..wc.socratic_lessons import LESSONS
from .common import get_user

router = APIRouter(prefix="/api/socratic", tags=["socratic"])
_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


class Start(BaseModel):
    user_id: str
    lesson: str


class Reply(BaseModel):
    user_id: str
    message: str = Field(max_length=1000)


class Speak(BaseModel):
    user_id: str
    text: str = Field(min_length=1, max_length=900)


def view(talk: SocraticTalk) -> dict:
    return {"id": talk.id, "lesson": talk.lesson, "title": LESSONS[talk.lesson]["title"],
            "topic": LESSONS[talk.lesson]["topic"], "status": talk.status, "messages": talk.messages}


async def load(db: AsyncSession, talk_id: str, user_id: str | None) -> SocraticTalk:
    user = await get_user(db, user_id)
    talk = await db.get(SocraticTalk, talk_id)
    if talk is None or talk.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return talk


@router.get("/lessons")
async def lessons() -> dict:
    return {"lessons": socratic.lesson_list(), "voice": settings.tts_enabled}


@router.post("")
async def start(body: Start, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, body.user_id)
    if body.lesson not in LESSONS:
        raise HTTPException(404, "Unknown lesson")
    step, ask = socratic.opening(body.lesson)
    talk = SocraticTalk(id=new_id(), user_id=user.id, lesson=body.lesson, step=step, attempts=0,
                        messages=[{"role": "tutor", "text": ask}])
    db.add(talk)
    await db.commit()
    return view(talk)


@router.post("/{talk_id}/reply")
async def reply(talk_id: str, body: Reply, db: AsyncSession = Depends(get_db)) -> dict:
    await load(db, talk_id, body.user_id)
    async with named_lock(_locks, talk_id):
        talk = await db.scalar(select(SocraticTalk).where(SocraticTalk.id == talk_id)
                               .with_for_update().execution_options(populate_existing=True))
        if talk is None:
            raise HTTPException(404, "Conversation not found")
        if talk.status == "complete":
            raise HTTPException(409, "This conversation is finished")
        result = socratic.respond(talk.lesson, talk.step, talk.attempts, body.message)
        talk.messages = [*talk.messages, {"role": "student", "text": body.message.strip()},
                         {"role": "tutor", "text": result["tutor"]}]
        talk.step, talk.attempts = result["step"], result["attempts"]
        if result["done"]:
            talk.status = "complete"
        await db.commit()
        return view(talk)


@router.get("/{talk_id}")
async def get_talk(talk_id: str, user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    return view(await load(db, talk_id, user_id))


@router.post("/speak")
async def speak(body: Speak, db: AsyncSession = Depends(get_db)) -> Response:
    await get_user(db, body.user_id)
    audio = await voice.synthesize(body.text)
    if audio is None:
        return Response(status_code=204)
    return Response(content=audio, media_type="audio/mpeg")
