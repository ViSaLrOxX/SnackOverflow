from __future__ import annotations

import unicodedata
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, BeforeValidator, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .. import allowlist
from ..auth import bearer_token, current_claims
from ..config import settings
from ..db import User, XPEvent, get_db
from ..services import xp
from .common import get_user, user_for_claims

router = APIRouter(prefix="/api/users", tags=["users"])
me_router = APIRouter(prefix="/api/me", tags=["users"])


def _clean_name(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    kept = "".join(ch for ch in value if unicodedata.category(ch) not in ("Cc", "Cf", "Zl", "Zp") and ch not in "<>")
    return " ".join(kept.split())


Name = Annotated[str, BeforeValidator(_clean_name), StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class CreateUser(BaseModel):
    name: Name
    role: Literal["student", "educator"] = "student"


class UpdateUser(BaseModel):
    leaderboard_opt_in: bool | None = None
    name: Name | None = None


def user_view(u: User) -> dict:
    return {"id": u.id, "name": u.name, "role": u.role, "leaderboard_opt_in": u.leaderboard_opt_in,
            "signed_in_with": "auth0" if u.auth_sub else "local"}


class SignUp(BaseModel):
    name: Annotated[str, BeforeValidator(_clean_name), StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    role: Literal["student", "educator"] | None = None


def _claims_name(claims: dict) -> str | None:
    for key in ("name", "nickname", "https://whisperchain/name", "email"):
        if isinstance(claims.get(key), str) and claims[key].strip():
            return claims[key].strip()[:80]
    return None


@me_router.post("")
async def sign_in(request: Request, body: SignUp | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    claims = current_claims()
    if claims is None:
        raise HTTPException(400, "Auth0 is not configured on the server; use POST /api/users")
    body = body or SignUp()
    user = await user_for_claims(db, claims)
    if (body.role == "educator" and (user is None or user.role != "educator")
            and not await allowlist.may_lecture(claims, bearer_token(request))):
        raise HTTPException(403, "Lecturer accounts are limited to approved email addresses")
    if user is None:
        user = User(auth_sub=claims["sub"], name=body.name or _claims_name(claims) or "Learner",
                    role=body.role or "student", email=claims.get("email"))
        db.add(user)
    else:
        if body.role:
            user.role = body.role
        if body.name and user.name == "Learner":
            user.name = body.name
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        user = await user_for_claims(db, claims)
        if user is None:
            raise
    return user_view(user)


@me_router.get("")
async def who_am_i(db: AsyncSession = Depends(get_db)) -> dict:
    claims = current_claims()
    user = await user_for_claims(db, claims) if claims else None
    if user is None:
        raise HTTPException(404, "Not signed up yet: POST /api/me")
    return user_view(user)


@me_router.get("/access")
async def access() -> dict:
    """Whether sign-in is limited to listed addresses. The sign-in check has already refused anyone else, so
    the agent server asks here to apply the same list."""
    return {"restricted": settings.auth_enabled and bool(settings.auth0_allowed_emails)}


@router.post("")
async def create_user(body: CreateUser, db: AsyncSession = Depends(get_db)) -> dict:
    if current_claims() is not None:
        raise HTTPException(403, "Sign in with Auth0 and use POST /api/me")
    user = User(name=body.name, role=body.role)
    db.add(user)
    await db.commit()
    return user_view(user)


@router.get("/{user_id}")
async def get_profile(user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    recent = await db.scalars(select(XPEvent).where(XPEvent.user_id == user_id)
                              .order_by(XPEvent.created_at.desc()).limit(20))
    return {
        **user_view(user),
        "xp": await xp.total_xp(db, user_id),
        "streak_days": await xp.current_streak(db, user_id),
        "recent_xp": [{"kind": e.kind, "points": e.points, "at": e.created_at.isoformat()} for e in recent],
        "badges": await xp.badges(db, user_id),
        "gaps": await xp.knowledge_gaps(db, user_id),
    }


@router.patch("/{user_id}")
async def update_user(user_id: str, body: UpdateUser, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    if body.leaderboard_opt_in is not None:
        user.leaderboard_opt_in = body.leaderboard_opt_in
    if body.name:
        user.name = body.name
    await db.commit()
    return user_view(user)


@router.get("/{user_id}/gaps")
async def get_gaps(user_id: str, db: AsyncSession = Depends(get_db)) -> list[dict]:
    await get_user(db, user_id)
    return await xp.knowledge_gaps(db, user_id)
