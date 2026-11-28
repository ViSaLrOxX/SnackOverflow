from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db import Course, CourseMember, User, get_db, new_id
from ..services import courses, throttle
from .common import get_lecturer, get_user
from .games import _lock
from .sessions import clean_course

router = APIRouter(prefix="/api/modules", tags=["modules"])
MAX_OWNED = 50
MAX_JOINED = 20


class NewModule(BaseModel):
    user_id: str
    name: str = Field(min_length=1, max_length=80)


class Join(BaseModel):
    user_id: str
    code: str = Field(min_length=4, max_length=20)
    agree: bool = False


class Current(BaseModel):
    user_id: str
    module_id: str | None = None


async def _view(db: AsyncSession, user: User) -> dict:
    teaching = await courses.owned(db, user.id)
    counts: Counter = Counter()
    if teaching:
        rows = await db.execute(select(CourseMember.course_id, func.count()).where(
            CourseMember.course_id.in_([c.id for c in teaching])).group_by(CourseMember.course_id))
        counts.update(dict(rows.all()))
    joined = await db.execute(
        select(CourseMember, Course, User.name).join(Course, Course.id == CourseMember.course_id)
        .join(User, User.id == Course.owner_id).where(CourseMember.user_id == user.id)
        .order_by(CourseMember.joined_at))
    return {
        "min_students": settings.insights_min_students,
        "teaching": [{"id": c.id, "name": c.name, "join_code": c.join_code, "members": counts[c.id]}
                     for c in teaching],
        "joined": [{"id": course.id, "name": course.name, "lecturer": lecturer, "current": member.current}
                   for member, course, lecturer in joined.all()],
    }


@router.get("")
async def my_modules(user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    return await _view(db, await get_user(db, user_id))


@router.post("")
async def open_module(body: NewModule, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_lecturer(db, body.user_id)
    name = clean_course(body.name)
    if not name:
        raise HTTPException(422, "Name the module")
    async with _lock(f"modules:{user.id}"):
        existing = await courses.owned(db, user.id)
        if len(existing) >= MAX_OWNED and all(c.name.casefold() != name.casefold() for c in existing):
            raise HTTPException(409, f"At most {MAX_OWNED} modules")
        await courses.get_or_create(db, user.id, name)
        await db.commit()
    return await _view(db, user)


@router.delete("/{module_id}")
async def close_module(module_id: str, user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_lecturer(db, user_id)
    course = await db.get(Course, module_id)
    if course is None or course.owner_id != user.id:
        raise HTTPException(404, "Module not found")
    await courses.withdraw(db, course.id)
    await db.delete(course)
    await db.commit()
    return await _view(db, user)


@router.post("/join")
async def join_module(body: Join, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, body.user_id)
    if not body.agree:
        raise HTTPException(400, "Agree to share your results before joining")
    ip = request.client.host if request.client else "unknown"
    throttle.module_by_user.check(user.id)
    throttle.module_by_ip.check(ip)
    course = await db.scalar(select(Course).where(Course.join_code == courses.clean_code(body.code)))
    if course is None:
        throttle.module_by_user.fail(user.id)
        throttle.module_by_ip.fail(ip)
        raise HTTPException(404, "No module has that code")
    throttle.module_by_user.clear(user.id)
    if course.owner_id == user.id:
        raise HTTPException(409, "This is your own module")
    async with _lock(f"member:{user.id}"):
        mine = list(await db.scalars(select(CourseMember).where(CourseMember.user_id == user.id)))
        member = next((m for m in mine if m.course_id == course.id), None)
        if member is None:
            if len(mine) >= MAX_JOINED:
                raise HTTPException(409, f"At most {MAX_JOINED} modules")
            member = CourseMember(id=new_id(), course_id=course.id, user_id=user.id)
            db.add(member)
        for other in mine:
            other.current = False
        member.current = True
        await db.commit()
    return await _view(db, user)


@router.put("/current")
async def choose_current(body: Current, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, body.user_id)
    async with _lock(f"member:{user.id}"):
        if body.module_id and not await db.scalar(select(CourseMember.id).where(
                CourseMember.user_id == user.id, CourseMember.course_id == body.module_id)):
            raise HTTPException(404, "You haven't joined that module")
        await db.execute(update(CourseMember).where(CourseMember.user_id == user.id).values(current=False))
        if body.module_id:
            await db.execute(update(CourseMember).where(
                CourseMember.user_id == user.id, CourseMember.course_id == body.module_id).values(current=True))
        await db.commit()
    return await _view(db, user)


@router.delete("/{module_id}/membership")
async def leave_module(module_id: str, user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    await courses.withdraw(db, module_id, user.id)
    await db.commit()
    return await _view(db, user)
