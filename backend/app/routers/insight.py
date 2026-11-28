from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..services import insight
from .common import get_user

router = APIRouter(prefix="/api/lecturer", tags=["lecturer"])


@router.get("/insights")
async def insights(user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    if user.role != "educator":
        raise HTTPException(403, "The lecturer dashboard is for educator accounts")
    return await insight.build(db, user)
