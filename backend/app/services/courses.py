from __future__ import annotations

import secrets

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import CalibrationAnswer, ConfidenceRecord, Course, CourseMember, new_id

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ONCE_SOURCES = ("daily", "socratic")


def new_join_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(8))


def clean_code(value: str) -> str:
    return "".join(value.split()).replace("-", "").upper()


async def owned(db: AsyncSession, owner_id: str) -> list[Course]:
    return list(await db.scalars(select(Course).where(Course.owner_id == owner_id).order_by(Course.name)))


async def get_or_create(db: AsyncSession, owner_id: str, name: str) -> Course:
    wanted = name.casefold()
    found = next((c for c in await owned(db, owner_id) if c.name.casefold() == wanted), None)
    if found:
        return found
    course = Course(id=new_id(), owner_id=owner_id, name=name, join_code=new_join_code())
    db.add(course)
    await db.flush()
    return course


async def withdraw(db: AsyncSession, course_id: str, user_id: str | None = None) -> None:
    mine = [ConfidenceRecord.course_id == course_id]
    members = [CourseMember.course_id == course_id]
    if user_id:
        mine.append(ConfidenceRecord.user_id == user_id)
        members.append(CourseMember.user_id == user_id)
    await db.execute(delete(ConfidenceRecord).where(
        *mine, ConfidenceRecord.confidence < 0, ConfidenceRecord.source.not_in(ONCE_SOURCES)))
    await db.execute(update(ConfidenceRecord).where(*mine).values(course_id=None, statuses=None))
    answers = [CalibrationAnswer.course_id == course_id]
    if user_id:
        answers.append(CalibrationAnswer.user_id == user_id)
    await db.execute(update(CalibrationAnswer).where(*answers).values(course_id=None))
    await db.execute(delete(CourseMember).where(*members))
