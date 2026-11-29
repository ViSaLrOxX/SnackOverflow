from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import datalog, facilitator, socratic_agent, websession
from .ai.llm import available_providers
from .auth import AuthMiddleware, current_claims
from .config import settings
from .db import ChainSession, SessionLocal, backend_name, init_db
from .routers import (arena, calibration, consent, extras, games, insight, insights, interviews, learning, modules,
                      orgs, sessions, socratic, users)
from .routers.common import actor
from .services import storage, voice
from .services.single_instance import single_instance
from .wc import uploadscan

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    with single_instance(settings.storage_dir):
        await init_db()
        await datalog.load_consents()
        yield


app = FastAPI(title="Whisper Chain API", lifespan=lifespan)


@app.exception_handler(datalog.DataLogUnavailable)
async def data_log_unavailable(_, error: datalog.DataLogUnavailable) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=503)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError) -> Response:
    try:
        return await request_validation_exception_handler(request, error)
    except RecursionError:
        # The usual reply repeats what was sent, which cannot be done for very deeply nested JSON.
        return JSONResponse({"detail": "the request body is nested too deeply"}, status_code=422)


app.add_middleware(datalog.MarkAgentRequests)
app.add_middleware(AuthMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])

app.include_router(users.me_router)
app.include_router(users.router)
app.include_router(sessions.router)
app.include_router(sessions.ws_router)
app.include_router(interviews.router)
app.include_router(arena.router)
app.include_router(extras.router)
app.include_router(games.router)
app.include_router(insight.router)
app.include_router(calibration.router)
app.include_router(socratic.router)
app.include_router(consent.router)
app.include_router(learning.router)
app.include_router(insights.router)
app.include_router(modules.router)
app.include_router(orgs.router)
app.include_router(websession.router)


@app.get("/api/health", tags=["system"])
async def health() -> dict:
    return {
        "ok": True,
        "auth": "auth0" if settings.auth_enabled else "off",
        "ai_providers": available_providers(),
        "analysis_provider": settings.analysis_provider,
        "interview_provider": settings.interview_provider,
        "speech_to_text": settings.stt_enabled,
        "voiced_replay": settings.tts_enabled,
        "voice_tutor": settings.voice_agent_enabled,
        "youtube": bool(settings.youtube_api_key) and not settings.offline_only,
        "paraphrase_check": settings.paraphrase_enabled,
        "nsfw_check": uploadscan.nsfw_available()[0],
        "offline_only": settings.offline_only,
        "database": backend_name(),
        "server_sign_in": settings.server_sign_in,
        "facilitator": facilitator.available(),
        "socratic_voice": socratic_agent.available(),
        "cloud_consent_required": settings.require_cloud_consent,
    }


@app.get("/api/media/{rel_path:path}", tags=["system"])
async def media(rel_path: str) -> FileResponse:
    path = storage.resolve(rel_path)
    if path is None:
        raise HTTPException(404, "Not found")
    stored = path.relative_to(settings.storage_dir.resolve()).as_posix()
    async with SessionLocal() as db:
        room = await db.get(ChainSession, stored.split("/")[0])
        if room is not None and room.offline and datalog.from_agent():
            raise HTTPException(403, "This room is offline-only, so its content isn't shared with the cloud agents")
        if current_claims() is not None and not await sessions.may_hear(db, stored, await actor(db, None)):
            raise HTTPException(403, "This recording belongs to a room you can't listen to")
    return FileResponse(path)


@app.get("/api/tutor/signed-url", tags=["tutor"])
async def tutor_signed_url(code: str | None = None, user_id: str | None = None) -> dict:
    if settings.offline_only:
        raise HTTPException(503, "Offline only mode is on")
    scope, offline = "general", False
    async with SessionLocal() as db:
        user_id = await actor(db, user_id)
        if code:
            session = await sessions.load(db, code)
            if not user_id:
                raise HTTPException(400, "user_id is required")
            sessions.require_part(session, user_id)
            scope, offline = session.id, session.offline
        elif user_id:
            scope = user_id
    if offline:
        raise HTTPException(409, "This room is offline only, so the voice tutor stays off")
    with datalog.scope(scope):
        if not datalog.cloud_allowed("elevenlabs"):
            raise HTTPException(403, "Cloud consent is required before the voice tutor can connect")
        try:
            return {"signed_url": await voice.agent_signed_url()}
        except voice.VoiceUnavailable as e:
            raise HTTPException(503, str(e)) from e
        except httpx.HTTPError as e:
            raise HTTPException(502, f"ElevenLabs error: {e}") from e
