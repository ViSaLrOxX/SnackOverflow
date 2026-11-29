from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..db import ChainSession, ConfidenceRecord, Course, User, get_db
from ..services import courses, insights
from ..wc import example_class
from .common import get_user

router = APIRouter(prefix="/api/insights", tags=["lecturer insights"])
ROOM_LIMIT = 200


class AdviceRequest(BaseModel):
    user_id: str
    course: str | None = None
    example: bool = False
    include_ai: bool = False


async def _data(db: AsyncSession, rooms: list[ChainSession], modules: list[Course], include_ai: bool,
                cloud_only: bool = False) -> insights.ClassData:
    chosen = [s for s in _finished(rooms) if not (cloud_only and s.offline)]
    data = insights.collect(chosen, include_ai)
    owners = {c.id: c.owner_id for c in modules}
    if owners:
        query = select(ConfidenceRecord).where(ConfidenceRecord.course_id.in_(owners)).order_by(
            ConfidenceRecord.created_at)
        records = [r for r in await db.scalars(query) if r.user_id != owners[r.course_id or ""]
                   and not (r.offline and (cloud_only or datalog.from_agent()))]
        own = await db.scalars(select(ChainSession.id).where(ChainSession.owner_id.in_(set(owners.values()))))
        insights.add_practice(data, records, set(own))
    return data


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


def _named(modules: list[Course], course: str | None) -> list[Course]:
    if not course or not course.strip():
        return modules
    wanted = course.strip().casefold()
    return [c for c in modules if c.name.casefold() == wanted]


def _finished(rooms: list[ChainSession]) -> list[ChainSession]:
    return [s for s in reversed(rooms) if s.status in insights.FINISHED]


@router.get("")
async def class_insights(user_id: str, course: str | None = None, include_ai: bool = False,
                         db: AsyncSession = Depends(get_db)) -> dict:
    user = await _lecturer(db, user_id)
    rooms = await _rooms(db, user.id)
    chosen = _in_course(rooms, course)
    owned = await courses.owned(db, user.id)
    modules: dict[str, str] = {}
    for name in [s.course for s in rooms] + [c.name for c in owned]:
        if name:
            modules.setdefault(name.casefold(), name)
    return {
        **insights.summarise(await _data(db, chosen, _named(owned, course), include_ai)), "example": False,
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
        chosen = _in_course(await _rooms(db, user.id), body.course)
        modules = _named(await courses.owned(db, user.id), body.course)
        shown = insights.summarise(await _data(db, chosen, modules, body.include_ai))
        shareable = insights.summarise(await _data(db, chosen, modules, body.include_ai, cloud_only=True))
    with datalog.scope(f"user:{user.id}"):
        made, problem = await insights.advise(shareable)
    if made:
        return {**made, "note": None}
    fallback = shown["recommendation"]
    if fallback is None:
        return {"text": "There isn't enough class data for a recommendation yet.", "why": "", "concept": None,
                "by": "rules", "note": None}
    if problem == "unsupported":
        note = "The model quoted a figure that isn't in your results, so its answer was discarded."
    elif not any(insights.advice_facts(shareable).values()):
        note = "Offline rooms are never sent to a provider, and the other rooms don't have enough students yet."
    else:
        note = "No AI provider answered, or cloud consent is missing, so this comes from the built-in rules."
    return {**fallback, "note": note}
