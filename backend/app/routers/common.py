from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated, overload

import httpx
from fastapi import HTTPException, UploadFile
from pydantic import StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..auth import current_claims
from ..db import User
from ..services import storage, voice
from ..services.knowledge_dna import KEY_POINT_LIMIT
from ..wc import uploadscan


async def user_for_claims(db: AsyncSession, claims: dict) -> User | None:
    return await db.scalar(select(User).where(User.auth_sub == claims["sub"]))


@overload
async def actor(db: AsyncSession, claimed_user_id: str) -> str: ...


@overload
async def actor(db: AsyncSession, claimed_user_id: None) -> str | None: ...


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


TEXT_LIMIT = 30000
KeyPointLine = Annotated[str, StringConstraints(max_length=KEY_POINT_LIMIT)]


def screen_text(text: str) -> None:
    notice = uploadscan.blocking_notice(text)
    if notice:
        raise HTTPException(422, f"This text carries a copyright notice (\"{notice}\"), "
                                 "so Whisper Chain cannot handle it")


async def read_input(session_id: str, text: str | None, audio: UploadFile | None, consent: bool,
                     min_chars: int = 1, screen: bool = False, keep_audio: bool = True) -> SpokenInput:
    spoken = await _read(session_id, text, audio, consent, keep_audio)
    try:
        if len(spoken.text) > TEXT_LIMIT:
            raise HTTPException(413, f"Study text exceeds {TEXT_LIMIT:,} characters")
        if len(spoken.text) < min_chars:
            raise HTTPException(400, f"{'Say' if spoken.mode == 'audio' else 'Write'} at least {min_chars} characters")
        if screen:
            screen_text(spoken.text)
    except HTTPException:
        await discard_recording(spoken)
        raise
    return spoken


async def discard_recording(spoken: SpokenInput) -> None:
    if spoken.audio_path:
        await asyncio.to_thread(storage.delete_file, spoken.audio_path)


@asynccontextmanager
async def removed_on_failure(paths: list[str]) -> AsyncIterator[None]:
    """Deletes these new files when the work that would record them fails. The list may grow during it."""
    try:
        yield
    except BaseException:
        for path in paths:
            await asyncio.to_thread(storage.delete_file, path)
        raise


@asynccontextmanager
async def kept_if_saved(spoken: SpokenInput) -> AsyncIterator[None]:
    """Deletes the recording when the work it was sent for fails, since nothing would then point to it."""
    try:
        yield
    except Exception:
        await discard_recording(spoken)
        raise


async def _read(session_id: str, text: str | None, audio: UploadFile | None, consent: bool, keep_audio: bool) -> SpokenInput:
    if audio is not None and audio.filename:
        if not consent:
            raise HTTPException(400, "Recording consent is required to upload audio (consent=true)")
        data = await audio.read(storage.MAX_BYTES + 1)
        try:
            path = None
            if keep_audio:
                path = await asyncio.to_thread(storage.save_audio, session_id, data, audio.filename)
            else:
                storage.audio_suffix(data, audio.filename)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        try:
            transcript, confidence = await voice.transcribe(data, audio.filename)
        except (voice.VoiceUnavailable, datalog.DataLogUnavailable) as e:
            if text and text.strip():
                return SpokenInput(text.strip(), "audio", path, None)
            if path:
                await asyncio.to_thread(storage.delete_file, path)
            raise HTTPException(503, str(e)) from e
        except httpx.HTTPError as e:
            if path:
                await asyncio.to_thread(storage.delete_file, path)
            raise HTTPException(502, f"Transcription failed: {e}") from e
        if not transcript:
            if path:
                await asyncio.to_thread(storage.delete_file, path)
            raise HTTPException(422, "No speech detected in the recording")
        return SpokenInput(transcript, "audio", path, confidence)

    if text and text.strip():
        return SpokenInput(text.strip(), "text")
    raise HTTPException(400, "Send either an audio file or text")


async def get_lecturer(db: AsyncSession, user_id: str | None) -> User:
    user = await get_user(db, user_id)
    if user.role != "educator":
        raise HTTPException(403, "This is for lecturer accounts")
    return user
