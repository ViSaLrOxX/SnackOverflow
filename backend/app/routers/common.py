from __future__ import annotations

from dataclasses import dataclass

import httpx
from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..auth import current_claims
from ..db import User
from ..services import storage, voice


async def user_for_claims(db: AsyncSession, claims: dict) -> User | None:
    return await db.scalar(select(User).where(User.auth_sub == claims["sub"]))


async def actor(db: AsyncSession, claimed_user_id: str | None) -> str | None:
    claims = current_claims()
    if claims is None:
        datalog.default_scope(claimed_user_id)
        return claimed_user_id
    user = await user_for_claims(db, claims)
    if user is None:
        raise HTTPException(403, "Finish sign-up first: POST /api/me")
    if claimed_user_id and claimed_user_id != user.id:
        raise HTTPException(403, "user_id does not match the signed-in user")
    datalog.default_scope(user.id)
    return user.id


async def get_user(db: AsyncSession, user_id: str | None) -> User:
    user_id = await actor(db, user_id)
    user = await db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(404, "User not found; create one with POST /api/users")
    return user


@dataclass
class SpokenInput:
    text: str
    mode: str
    audio_path: str | None = None
    confidence: float | None = None


async def read_input(session_id: str, text: str | None, audio: UploadFile | None, consent: bool,
                     min_chars: int = 1) -> SpokenInput:
    if audio is not None and audio.filename:
        if not consent:
            raise HTTPException(400, "Recording consent is required to upload audio (consent=true)")
        data = await audio.read(storage.MAX_BYTES + 1)
        try:
            path = storage.save_audio(session_id, data, audio.filename)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        try:
            transcript, confidence = await voice.transcribe(data, audio.filename)
        except voice.VoiceUnavailable as e:
            if text and text.strip():
                return SpokenInput(text.strip(), "audio", path, None)
            storage.delete_file(path)
            raise HTTPException(503, str(e)) from e
        except httpx.HTTPError as e:
            storage.delete_file(path)
            raise HTTPException(502, f"Transcription failed: {e}") from e
        if not transcript:
            storage.delete_file(path)
            raise HTTPException(422, "No speech detected in the recording")
        return SpokenInput(transcript, "audio", path, confidence)

    if text and text.strip():
        if len(text.strip()) < min_chars:
            raise HTTPException(400, f"Write at least {min_chars} characters")
        return SpokenInput(text.strip(), "text")
    raise HTTPException(400, "Send either an audio file or text")


async def get_lecturer(db: AsyncSession, user_id: str | None) -> User:
    user = await get_user(db, user_id)
    if user.role != "educator":
        raise HTTPException(403, "This is for lecturer accounts")
    return user
