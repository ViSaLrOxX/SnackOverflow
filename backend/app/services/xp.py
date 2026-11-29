from __future__ import annotations

from typing import Any
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..db import ChainSession, ConceptChange, KeyPoint, Turn, User, XPEvent, now

XP = {
    "daily_challenge": 20,
    "chain_participation": 30,
    "knowledge_repair": 50,
    "mock_interview": 50,
    "improvement": 40,
    "group_challenge": 100,
    "seven_day_streak": 150,
    "boss_defeated": 60,
}

DAILY_CAP = {"daily_challenge": 1, "seven_day_streak": 1}
DEFAULT_CAP = 5

BADGES = {
    "first_chain": ("First chain", "chain_participation"),
    "repairer": ("Knowledge repair", "knowledge_repair"),
    "interviewee": ("Mock interview done", "mock_interview"),
    "streak_7": ("Seven-day streak", "seven_day_streak"),
    "boss_slayer": ("Boss defeated", "boss_defeated"),
    "improver": ("Improved on a previous attempt", "improvement"),
    "daily": ("Daily challenge", "daily_challenge"),
    "team_player": ("Group challenge", "group_challenge"),
}


def _day(dt: datetime) -> date:
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).date()


async def reserve(db: AsyncSession, user_ids: list[str]) -> None:
    if db.get_bind().dialect.name != "postgresql":
        return
    for user_id in user_ids:
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:user_id))"), {"user_id": user_id})


async def award(db: AsyncSession, user_id: str | None, kind: str,
                session_id: str | None = None, ref_id: str | None = None) -> list[XPEvent]:
    if not user_id:
        return []
    await reserve(db, [user_id])
    if ref_id:
        exists = await db.scalar(select(XPEvent.id).where(
            XPEvent.user_id == user_id, XPEvent.kind == kind, XPEvent.ref_id == ref_id))
        if exists:
            return []
    today = _day(now())
    midnight = datetime(today.year, today.month, today.day, tzinfo=timezone.utc)
    made = await db.scalar(select(func.count()).select_from(XPEvent).where(
        XPEvent.user_id == user_id, XPEvent.kind == kind, XPEvent.created_at >= midnight,
        XPEvent.created_at < midnight + timedelta(days=1)))
    if (made or 0) >= DAILY_CAP.get(kind, DEFAULT_CAP):
        return []
    events = [XPEvent(user_id=user_id, session_id=session_id, kind=kind, points=XP[kind], ref_id=ref_id)]
    db.add(events[0])
    await db.flush()

    streak = await current_streak(db, user_id)
    if streak and streak % 7 == 0:
        bonus_ref = f"s-{today.isoformat()}"
        refs = [bonus_ref, f"streak-{today.isoformat()}"]
        if not await db.scalar(select(XPEvent.id).where(XPEvent.user_id == user_id, XPEvent.ref_id.in_(refs))):
            bonus = XPEvent(user_id=user_id, kind="seven_day_streak", points=XP["seven_day_streak"], ref_id=bonus_ref)
            db.add(bonus)
            events.append(bonus)
    return events


async def badges(db: AsyncSession, user_id: str) -> list[dict]:
    kinds = set(await db.scalars(select(XPEvent.kind).where(XPEvent.user_id == user_id).distinct()))
    return [{"id": bid, "label": label} for bid, (label, kind) in BADGES.items() if kind in kinds]


async def current_streak(db: AsyncSession, user_id: str) -> int:
    rows = await db.scalars(select(XPEvent.created_at).where(XPEvent.user_id == user_id))
    days = {_day(d) for d in rows}
    today = _day(now())
    start = today if today in days else today - timedelta(days=1)
    streak = 0
    while start - timedelta(days=streak) in days:
        streak += 1
    return streak


async def total_xp(db: AsyncSession, user_id: str) -> int:
    total = await db.scalar(select(func.coalesce(func.sum(XPEvent.points), 0)).where(XPEvent.user_id == user_id))
    return int(total or 0)


async def leaderboard(db: AsyncSession, scope: str, days: int, limit: int = 20) -> list[dict]:
    since = now() - timedelta(days=days)
    rows = (await db.execute(
        select(XPEvent.user_id, XPEvent.session_id, XPEvent.points, User.name, User.leaderboard_opt_in)
        .join(User, User.id == XPEvent.user_id)
        .where(XPEvent.created_at >= since)
    )).all()

    if scope == "group":
        points: dict[str, int] = defaultdict(int)
        members: dict[str, set[str]] = defaultdict(set)
        for user_id, session_id, pts, _, _ in rows:
            if session_id:
                points[session_id] += pts
                members[session_id].add(user_id)
        sessions = {s.id: s for s in await db.scalars(select(ChainSession).where(ChainSession.id.in_(points)))}
        board: list[dict[str, Any]] = [
            {"session_code": sessions[sid].code, "topic": sessions[sid].topic, "members": len(members[sid]),
             "xp_per_member": round(points[sid] / len(members[sid]), 1)}
            for sid in points if sid in sessions and len(members[sid]) > 1 and sessions[sid].visibility == "public"
            and not (sessions[sid].offline and datalog.from_agent())
        ]
        board.sort(key=lambda r: r["xp_per_member"], reverse=True)
        return board[:limit]

    totals: dict[str, int] = defaultdict(int)
    names: dict[str, str] = {}
    for user_id, _, pts, name, opted_in in rows:
        if opted_in:
            totals[user_id] += pts
            names[user_id] = name
    board = [{"user_id": u, "name": names[u], "xp": x} for u, x in totals.items()]
    board.sort(key=lambda r: r["xp"], reverse=True)
    return board[:limit]


async def gap_room(db: AsyncSession, user_id: str, text: str | None) -> str | None:
    """The room a practice target was copied from: the latest one where this user lost or changed that key point."""
    if not text:
        return None
    return await db.scalar(
        select(Turn.session_id)
        .join(ConceptChange, ConceptChange.turn_id == Turn.id)
        .join(KeyPoint, KeyPoint.id == ConceptChange.key_point_id)
        .where(Turn.user_id == user_id, ConceptChange.status.in_(["distorted", "omitted"]), KeyPoint.text == text.strip())
        .order_by(Turn.created_at.desc())
        .limit(1))


async def knowledge_gaps(db: AsyncSession, user_id: str, limit: int = 10) -> list[dict]:
    rows = (await db.execute(
        select(ConceptChange.status, ConceptChange.note, KeyPoint.text, ChainSession.topic,
               ChainSession.code, Turn.created_at, ChainSession.offline)
        .join(Turn, Turn.id == ConceptChange.turn_id)
        .join(KeyPoint, KeyPoint.id == ConceptChange.key_point_id)
        .join(ChainSession, ChainSession.id == Turn.session_id)
        .where(Turn.user_id == user_id, ConceptChange.status.in_(["distorted", "omitted"]),
               or_(ChainSession.status.in_(["repair", "complete"]), ChainSession.owner_id == user_id))
        .order_by(Turn.created_at.desc())
        .limit(limit)
    )).all()
    return [{"status": s, "note": n, "key_point": kp, "topic": t, "session_code": c, "at": at.isoformat(),
             "offline": bool(offline)}
            for s, n, kp, t, c, at, offline in rows
            if not (offline and datalog.from_agent())]
