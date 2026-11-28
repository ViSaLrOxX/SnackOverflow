from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..db import ChainSession, User, get_db
from ..services import insights
from ..wc import example_class
from .common import get_user

router = APIRouter(prefix="/api/insights", tags=["lecturer insights"])
ROOM_LIMIT = 200


class AdviceRequest(BaseModel):
    user_id: str
    course: str | None = None
    example: bool = False


async def _rooms(db: AsyncSession, owner_id: str) -> list[ChainSession]:
    rows = await db.scalars(select(ChainSession).where(ChainSession.owner_id == owner_id)
                            .order_by(ChainSession.created_at.desc()).limit(ROOM_LIMIT))
    return [s for s in rows if not (s.offline and datalog.from_agent())]


async def _lecturer(db: AsyncSession, user_id: str) -> User:
    user = await get_user(db, user_id)
    if user.role != "educator":
        raise HTTPException(403, "The class insights are for educator accounts")
    return user


def _in_course(rooms: list[ChainSession], course: str | None) -> list[ChainSession]:
    if not course or not course.strip():
        return rooms
    wanted = course.strip().casefold()
    return [s for s in rooms if (s.course or "").casefold() == wanted]


def _finished(rooms: list[ChainSession]) -> list[ChainSession]:
    return [s for s in reversed(rooms) if s.status in insights.FINISHED]


@router.get("")
async def class_insights(user_id: str, course: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user = await _lecturer(db, user_id)
    rooms = await _rooms(db, user.id)
    chosen = _in_course(rooms, course)
    modules: dict[str, str] = {}
    for s in rooms:
        if s.course:
            modules.setdefault(s.course.casefold(), s.course)
    return {
        **insights.summarise(insights.collect(_finished(chosen))), "example": False,
        "module": (course or "").strip() or None, "modules": sorted(modules.values(), key=str.casefold),
        "running": sum(s.status == "active" for s in chosen),
        "room_list": [{"code": s.code, "topic": s.topic, "module": s.course, "status": s.status} for s in rooms[:30]],
    }


def _example() -> dict:
    return {**insights.summarise(example_class.data()), "example": True, "module": example_class.MODULE,
            "modules": [], "running": 0, "room_list": []}


@router.get("/example")
async def example_insights() -> dict:
    return _example()


@router.post("/advice")
async def teaching_advice(body: AdviceRequest, db: AsyncSession = Depends(get_db)) -> dict:
    user = await _lecturer(db, body.user_id)
    if body.example:
        shareable = shown = _example()
    else:
        chosen = _finished(_in_course(await _rooms(db, user.id), body.course))
        shown = insights.summarise(insights.collect(chosen))
        shareable = insights.summarise(insights.collect([s for s in chosen if not s.offline]))
    with datalog.scope(f"user:{user.id}"):
        made = await insights.advise(shareable)
    if made:
        return {**made, "note": None}
    fallback = shown["recommendation"]
    if fallback is None:
        return {"text": "There isn't enough class data for a recommendation yet.", "why": "", "concept": None,
                "by": "rules", "note": None}
    if not shareable["concepts"]:
        note = "Offline rooms are never sent to a provider, and the other rooms don't have enough students yet."
    else:
        note = "No AI provider answered, or cloud consent is missing, so this comes from the built-in rules."
    return {**fallback, "note": note}
