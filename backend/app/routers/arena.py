"""The Arena hub, Misconception Detective and leaderboards. Daily, boss and duel games live in games.py."""
from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..db import Challenge, GameDoc, get_db, new_id
from ..services import confidence as calibration, detective, xp
from ..wc.content import BOSSES, CASES, DUEL_TOPICS
from .common import actor, get_user
from .games import (MAX_HEARTS, MAX_PLAYERS, UserRef, _lock, boss_status, daily_solved, earned, todays_case)

router = APIRouter(prefix="/api", tags=["arena"])


FACT_LIMIT = 1000
ANSWER_LIMIT = 4000
RECENT_GAMES = 8
Reply = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=ANSWER_LIMIT)]


class NewDetective(BaseModel):
    user_id: str
    topic: str | None = Field(None, max_length=200)
    fact: str | None = Field(None, max_length=FACT_LIMIT)
    source: Literal["auto", "gaps", "bank"] = "auto"


class DetectiveAnswer(BaseModel):
    user_id: str
    answer: Reply
    confidence: int | None = Field(None, ge=0, le=100, strict=True)


@router.get("/leaderboard")
async def get_leaderboard(scope: Literal["individual", "group"] = "individual",
                          days: int = Query(7, ge=1, le=3650),
                          db: AsyncSession = Depends(get_db)) -> list[dict]:
    return await xp.leaderboard(db, scope, days)


@router.get("/arena/catalog")
async def catalog() -> dict:
    """What there is to play, and the rules, without giving any answers away."""
    return {
        "bosses": [{"id": key, "name": b["name"], "topic": b["topic"], "question": b["question"],
                    "ideas": len(b["points"].split("\n"))} for key, b in BOSSES.items()],
        "duel_topics": [{"id": t["id"], "topic": t["topic"], "ideas": len(t["points"])} for t in DUEL_TOPICS],
        "case_topics": [c["topic"] for c in CASES],
        "rules": {"boss_hearts": MAX_HEARTS, "boss_players": MAX_PLAYERS, "xp": xp.XP,
                  "daily_cap": {kind: xp.DAILY_CAP.get(kind, xp.DEFAULT_CAP) for kind in xp.XP}},
    }


def _fact_ref(fact: str) -> str:
    """XP for a case is paid once per idea, however many times it is replayed."""
    return "f" + hashlib.sha256(fact.casefold().encode()).hexdigest()[:15]


async def _cases(db: AsyncSession, user_id: str) -> list[Challenge]:
    rows = await db.scalars(select(Challenge).where(Challenge.user_id == user_id)
                            .order_by(Challenge.created_at, Challenge.id))
    return [c for c in rows if c.kind.startswith("detective")]


def _solved(case: Challenge) -> bool:
    return bool(case.result and case.result.get("found_error") and case.result.get("explained_correctly"))


async def _case_view(db: AsyncSession, case: Challenge) -> dict:
    source = case.kind.partition("_")[2] or "gaps"
    return {"id": case.id, "topic": case.topic, "statement": case.planted_statement,
            "prompt": "Find the error, explain why it is wrong, and correct it.", "source": source,
            "xp_available": source != "own" and not await earned(db, case.user_id, _fact_ref(case.source_fact))}


async def _open_case(db: AsyncSession, user_id: str) -> dict | None:
    """The newest case, if it is still waiting for an answer."""
    cases = await _cases(db, user_id)
    if not cases or cases[-1].result is not None:
        return None
    if cases[-1].offline and datalog.from_agent():
        return None
    return await _case_view(db, cases[-1])


async def _recent_games(db: AsyncSession, user_id: str) -> list[dict]:
    rows = await db.scalars(select(GameDoc).where(GameDoc.kind.in_(["boss", "duel"]))
                            .order_by(GameDoc.created_at.desc()).limit(500))
    games = []
    for doc in rows:
        d = doc.data
        if d.get("offline") and datalog.from_agent():
            continue
        if doc.kind == "boss":
            if not any(p["id"] == user_id for p in d["players"]):
                continue
            title, status = d["boss"], boss_status(d)
        else:
            if user_id not in d["players"] and d.get("owner") != user_id:
                continue
            title = d["topic"]
            status = "done" if d["done"] else "waiting" if user_id in d["players"] else "your turn"
        games.append({"kind": doc.kind, "id": doc.id, "title": title, "status": status})
        if len(games) == RECENT_GAMES:
            break
    return games


@router.get("/arena/summary")
async def summary(user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    total = await xp.total_xp(db, user.id)
    board = await xp.leaderboard(db, "individual", 7, limit=None)
    rank = next((i for i, row in enumerate(board, 1) if row["user_id"] == user.id), None)
    day = todays_case()[1]
    return {"xp": total, **xp.level(total), "streak_days": await xp.current_streak(db, user.id),
            "badges": await xp.badges(db, user.id), "leaderboard_opt_in": user.leaderboard_opt_in,
            "weekly_rank": rank, "weekly_ranked": len(board),
            "daily": {"day": day, "solved": await daily_solved(db, user.id, day)},
            "cases_solved": sum(_solved(c) for c in await _cases(db, user.id)),
            "open_case": await _open_case(db, user.id), "games": await _recent_games(db, user.id)}


def _bank_case(cases: list[Challenge], options: list[dict]) -> dict:
    """Unsolved ideas first, then whichever has been seen least."""
    solved = {c.source_fact for c in cases if _solved(c)}
    seen = [c.source_fact for c in cases]
    return min(options, key=lambda o: (o["fact"] in solved, seen.count(o["fact"])))


@router.post("/challenges/detective")
async def new_detective_case(body: NewDetective, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, body.user_id)
    topic, fact = (body.topic or "").strip(), (body.fact or "").strip()
    cases = await _cases(db, user.id)
    offline, source, ready = False, "own", None
    if not fact:
        if topic:
            matching = [c for c in CASES if c["topic"].casefold() == topic.casefold()]
            if not matching:
                raise HTTPException(422, "Add the correct idea for your own topic, or pick a built-in topic: "
                                         f"{', '.join(c['topic'] for c in CASES)}")
            source, ready = "bank", _bank_case(cases, matching)
        else:
            gaps = [] if body.source == "bank" else await xp.knowledge_gaps(db, user.id, limit=20)
            if gaps:
                solved = {c.source_fact for c in cases if _solved(c)}
                gap = next((g for g in gaps if g["key_point"] not in solved), gaps[0])
                source, topic, fact, offline = "gaps", gap["topic"], gap["key_point"], gap["offline"]
            elif body.source == "gaps":
                raise HTTPException(400, "There are no gaps to practise yet: you have no lost or distorted ideas from "
                                         "turns of your own (a guide only sets the lecture and has no turns). Try a "
                                         "built-in case, or take a turn in a chain first")
            else:
                source, ready = "bank", _bank_case(cases, CASES)
    if ready:
        topic, fact, planted = ready["topic"], ready["fact"], ready["statement"]
        explanation = f"The statement slips in a common misconception. The correct statement is: {fact}."
    else:
        with datalog.scope(f"user:{user.id}", offline=offline):
            planted, explanation = await detective.new_case(topic or "General", fact)
    case = Challenge(id=new_id(), user_id=user.id, kind=f"detective_{source}", topic=topic or "General",
                     source_fact=fact, planted_statement=planted, error_explanation=explanation, offline=offline)
    db.add(case)
    await db.commit()
    return await _case_view(db, case)


@router.get("/challenges/detective/open")
async def open_detective_case(user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_user(db, user_id)
    return {"case": await _open_case(db, user.id)}


async def _unanswered(db: AsyncSession, challenge_id: str, user_id: str) -> Challenge:
    case = await db.get(Challenge, challenge_id, populate_existing=True)
    if case is None or case.user_id != user_id:
        raise HTTPException(404, "Challenge not found")
    if case.offline and datalog.from_agent():
        raise HTTPException(403, "This case comes from an offline-only room, so it isn't shared with the cloud agents")
    if case.result is not None:
        raise HTTPException(409, "Already answered")
    return case


@router.post("/challenges/{challenge_id}/skip")
async def skip_detective_case(challenge_id: str, body: UserRef, db: AsyncSession = Depends(get_db)) -> dict:
    user_id = await actor(db, body.user_id)
    async with _lock(f"case:{challenge_id}"):
        case = await _unanswered(db, challenge_id, user_id)
        case.result = {"found_error": False, "explained_correctly": False, "skipped": True}
        await db.commit()
        return {"error_explanation": case.error_explanation, "correct_fact": case.source_fact}


@router.post("/challenges/{challenge_id}/answer")
async def answer_detective_case(challenge_id: str, body: DetectiveAnswer, db: AsyncSession = Depends(get_db)) -> dict:
    user_id = await actor(db, body.user_id)
    async with _lock(f"case:{challenge_id}"):
        case = await _unanswered(db, challenge_id, user_id)
        with datalog.scope(f"user:{user_id}", offline=case.offline):
            verdict = await detective.judge(case.topic, case.source_fact, case.planted_statement,
                                            case.error_explanation, body.answer)
            marked_by = verdict.pop("marked_by", "rules")
        case.answer, case.result = body.answer, verdict
        accuracy = 50.0 * (bool(verdict["found_error"]) + bool(verdict["explained_correctly"]))
        solved = accuracy == 100
        async with xp.guard(user_id):
            outcome = await calibration.record(
                db, user_id, topic=case.topic, source="detective", confidence=body.confidence, accuracy=accuracy,
                question=f"Someone claims “{case.planted_statement}” What is wrong with that, and what really happens?",
                points=[{"text": case.source_fact}], marked_by=marked_by, ref_id=case.id, offline=case.offline,
                statuses=["retained" if solved else "partial" if accuracy else "omitted"], answer=body.answer)
            awarded = []
            if solved and case.kind != "detective_own":
                awarded = await xp.award(db, user_id, "detective_solved", ref_id=_fact_ref(case.source_fact))
            await db.commit()
        return {**verdict, "solved": solved, "error_explanation": case.error_explanation,
                "correct_fact": case.source_fact, "calibration": outcome,
                "xp_awarded": [{"kind": e.kind, "points": e.points} for e in awarded]}
