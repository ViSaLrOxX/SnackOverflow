from __future__ import annotations

import asyncio
from collections import Counter

import anyio.from_thread
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from .. import datalog
from ..config import settings
from ..db import ChainSession, KeyPoint, get_db, new_id
from ..services import knowledge_dna, storage
from ..services.knowledge_dna import KEY_POINT_LIMIT
from ..wc import drift, uploadscan
from ..wc.judge import parse_key_point
from ..wc.sample import SAMPLE
from .common import TEXT_LIMIT, actor, get_user, removed_on_failure, screen_text
from .sessions import add_turn, clean_course, load, require_owner, session_view

router = APIRouter(prefix="/api", tags=["extras"])


class UserRef(BaseModel):
    user_id: str


class Lecture(BaseModel):
    user_id: str
    title: str = Field("Lecture notes", max_length=120)
    notes: str = Field(min_length=20, max_length=12000)
    students: int = Field(3, ge=2, le=5)
    points: int = Field(4, ge=2, le=5)
    offline: bool = False
    course: str | None = Field(None, max_length=80)


def _new_session(owner_id: str, topic: str, turns: int, offline: bool, key_points: list[tuple[str, list[str]]],
                 reference: str) -> ChainSession:
    session = ChainSession(id=new_id(), owner_id=owner_id, topic=topic, mode="individual", visibility="private",
                           max_turns=turns, offline=offline, status="active", reference_text=reference)
    session.key_points = [KeyPoint(id=new_id(), idx=i, text=t, wrong=w or None, approved=True)
                          for i, (t, w) in enumerate(key_points)]
    session.turns, session.repairs = [], []
    return session


@router.post("/sample")
async def sample_chain(body: UserRef, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, body.user_id)
    texts = SAMPLE["transcripts"]
    session = _new_session(user.id, SAMPLE["title"], len(texts) - 1, True,
                           [parse_key_point(line) for line in SAMPLE["key_points"]], texts[0])
    session.reference_audio = await asyncio.to_thread(
        storage.save_audio, session.id, SAMPLE["audio"](0), "voice0.wav")
    async with removed_on_failure([session.reference_audio]):
        db.add(session)
        await db.commit()
    with datalog.scope(session.id, offline=True):
        for i, text in enumerate(texts[1:], 1):
            path = await asyncio.to_thread(storage.save_audio, session.id, SAMPLE["audio"](i), f"voice{i}.wav")
            async with removed_on_failure([path]):
                await add_turn(db, session, text=text, display_name=f"Sample voice {i} (synthetic)", is_ai=True,
                               input_mode="audio", audio_path=path)
    return session_view(session, user.id)


@router.post("/lecture")
async def lecture_to_chain(body: Lecture, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, body.user_id)
    screen_text(body.notes)
    try:
        sentences = drift.pick_sentences(body.notes, body.points)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    session = _new_session(user.id, body.title.strip() or "Lecture notes", body.students, body.offline,
                           [(drift.key_point(s, KEY_POINT_LIMIT), []) for s in sentences], " ".join(sentences))
    session.course = clean_course(body.course)
    db.add(session)
    await db.commit()
    previous = session.reference_text or ""
    with datalog.scope(session.id, offline=session.offline):
        for i in range(body.students):
            style = drift.PATTERNS[i % len(drift.PATTERNS)]
            previous, planted = drift.drift(previous, style)
            await add_turn(db, session, text=previous, display_name=f"AI participant ({style})", is_ai=True,
                           ai_style=style, planted_change=planted)
    return session_view(session, user.id)


@router.get("/dashboard")
async def class_dashboard(user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    rows = await db.scalars(select(ChainSession).where(
        ChainSession.owner_id == user.id, ChainSession.status.in_(["repair", "complete"]))
        .order_by(ChainSession.created_at.desc()).limit(50))
    sessions = [s for s in rows if not (s.offline and datalog.from_agent())]
    points: dict[str, dict] = {}
    step_hits: Counter = Counter()
    for session in sessions:
        for row in knowledge_dna.build_dna(session, reveal=True)["key_points"]:
            item = points.setdefault(row["text"], {"sessions": 0, "drifted": 0, "steps": Counter(), "kinds": Counter()})
            item["sessions"] += 1
            first = row["first_change"]
            if first:
                turn = first["turn_index"] + 1
                item["drifted"] += 1
                item["steps"][turn] += 1
                item["kinds"][first["status"]] += 1
                step_hits[turn] += 1
    table = [{"text": text, "sessions": p["sessions"], "drifted": p["drifted"],
              "rate": round(p["drifted"] / p["sessions"], 2),
              "usual_turn": p["steps"].most_common(1)[0][0] if p["steps"] else None,
              "usual_kind": p["kinds"].most_common(1)[0][0] if p["kinds"] else None}
             for text, p in points.items()]
    table.sort(key=lambda r: (-r["rate"], -r["sessions"], r["text"]))
    return {"sessions": len(sessions), "points": table,
            "turns": [{"turn": t, "first_changes": n} for t, n in sorted(step_hits.items())],
            "hardest_turn": step_hits.most_common(1)[0][0] if step_hits else None,
            "recent": [{"code": s.code, "topic": s.topic} for s in sessions[:10]]}


def _library_path(user_id: str):

    return settings.storage_dir.parent / "scan_libraries" / f"{user_id}.json"


@router.post("/scan")
async def scan_upload(user_id: str = Form(...), file: UploadFile = File(...), web_consent: bool = Form(False),
                      room_code: str | None = Form(None, max_length=8), db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    room = await load(db, room_code) if room_code is not None else None
    if room is not None:
        require_owner(room, user.id)
    data = await file.read(uploadscan.MAX_UPLOAD + 1)
    if not data:
        raise HTTPException(400, "The file is empty")
    if len(data) > uploadscan.MAX_UPLOAD:
        raise HTTPException(413, "File too large (max 25 MB)")
    name = (file.filename or "upload")[:120]
    library = uploadscan.load_library(_library_path(user.id))
    allowed, reason = web_consent, "Tick the web search box to look for the source online."
    if settings.offline_only:
        allowed, reason = False, "Offline only mode is on, so the source search was skipped."
    elif room is not None and room.offline:
        allowed, reason = False, "This room is offline, so the source search was skipped."
    unlogged: list[datalog.DataLogUnavailable] = []

    async def note(*call) -> None:
        with datalog.scope(f"user:{user.id}"):
            await datalog.record(*call)

    def logged(*call) -> None:
        try:
            anyio.from_thread.run(note, *call)
        except datalog.DataLogUnavailable as e:
            unlogged.append(e)
            raise

    try:
        result = await run_in_threadpool(uploadscan.scan, name, data, library, allowed, logged, reason)
        if unlogged:
            raise unlogged[0]
        text = result.pop("text")
        if not result["flagged"]:
            result["text"] = text[:TEXT_LIMIT]
            result["truncated"] = len(text) > TEXT_LIMIT
            await run_in_threadpool(uploadscan.remember, _library_path(user.id), name, text)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return result


@router.get("/data-log")
async def my_data_log(user_id: str | None = None, db: AsyncSession = Depends(get_db)) -> list[dict]:
    user_id = await actor(db, user_id)
    user = await get_user(db, user_id)
    return await datalog.entries(db, user.id, f"user:{user.id}")
