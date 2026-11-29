from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..db import ConsentRecord, get_db, now
from .common import actor
from .sessions import load, require_owner

router = APIRouter(prefix="/api", tags=["consent"])

PROVIDERS = {"gemini", "openai", "anthropic", "openrouter", "groq", "mistral", "cloudflare", "cohere", "elevenlabs",
             "youtube"}


class ConsentBody(BaseModel):
    user_id: str | None = None
    names: list[str] = Field(min_length=1, max_length=20)
    providers: list[str] = Field(min_length=1)


def clean(body: ConsentBody) -> tuple[list[str], list[str]]:
    names = [n.strip()[:60] for n in body.names if n.strip()]
    if not names:
        raise HTTPException(400, "Record who agrees to cloud use")
    unknown = [p for p in body.providers if p not in PROVIDERS]
    if unknown:
        raise HTTPException(400, f"Unknown provider: {unknown[0]}")
    return names, sorted(set(body.providers))


async def save(db: AsyncSession, scope: str, names: list[str], providers: list[str]) -> dict:
    record = await db.get(ConsentRecord, scope)
    if record is None:
        record = ConsentRecord(scope=scope)
        db.add(record)
    record.names, record.providers, record.given_at = names, providers, now()
    await db.commit()
    datalog.set_consent(scope, providers)
    return {"given": True, "names": names, "providers": providers, "given_at": record.given_at.isoformat()}


async def remove(db: AsyncSession, scope: str) -> dict:
    record = await db.get(ConsentRecord, scope)
    if record:
        await db.delete(record)
        await db.commit()
    datalog.set_consent(scope, None)
    return {"given": False}


async def view(db: AsyncSession, scope: str) -> dict:
    record = await db.get(ConsentRecord, scope)
    if record is None:
        return {"given": False, "names": [], "providers": []}
    return {"given": True, "names": record.names, "providers": record.providers,
            "given_at": record.given_at.isoformat()}


@router.put("/sessions/{code}/consent")
async def put_session_consent(code: str, body: ConsentBody, db: AsyncSession = Depends(get_db)) -> dict:
    user_id = await actor(db, body.user_id)
    session = await load(db, code)
    require_owner(session, user_id)
    names, providers = clean(body)
    return await save(db, session.id, names, providers)


@router.delete("/sessions/{code}/consent")
async def withdraw_session_consent(code: str, user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user_id = await actor(db, user_id)
    session = await load(db, code)
    require_owner(session, user_id)
    return await remove(db, session.id)


@router.get("/sessions/{code}/consent")
async def get_session_consent(code: str, user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user_id = await actor(db, user_id)
    session = await load(db, code)
    shown = await view(db, session.id)
    if session.owner_id != user_id:
        shown["names"] = []
    return shown


@router.put("/consent")
async def put_user_consent(body: ConsentBody, db: AsyncSession = Depends(get_db)) -> dict:
    user_id = await actor(db, body.user_id)
    if not user_id:
        raise HTTPException(400, "user_id is required")
    names, providers = clean(body)
    return await save(db, user_id, names, providers)


@router.delete("/consent")
async def withdraw_user_consent(user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user_id = await actor(db, user_id)
    if not user_id:
        raise HTTPException(400, "user_id is required")
    return await remove(db, user_id)


@router.get("/consent")
async def get_user_consent(user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user_id = await actor(db, user_id)
    if not user_id:
        raise HTTPException(400, "user_id is required")
    return await view(db, user_id)


@router.get("/egress")
async def user_egress(user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user_id = await actor(db, user_id)
    if not user_id:
        raise HTTPException(400, "user_id is required")
    rows = await datalog.entries(db, user_id, f"user:{user_id}")
    return {"entries": rows, "total_bytes": sum(r["bytes"] for r in rows)}
