from __future__ import annotations

import logging
import secrets
import string
from collections.abc import AsyncIterator
from datetime import datetime, timezone

from sqlalchemy import (
    JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, inspect, text,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from .config import BACKEND_DIR, reachable, settings

log = logging.getLogger(__name__)


def _make_engine(url: str) -> AsyncEngine:
    if not url.startswith("postgresql"):
        return create_async_engine(url)
    return create_async_engine(url, pool_pre_ping=True, connect_args={"timeout": 10})


engine = _make_engine(settings.database_url)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
tiger_error: str | None = None


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return secrets.token_hex(6)


def new_code() -> str:
    return "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(5))


class UTCDateTime(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(16), default="student")
    auth_sub: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    leaderboard_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class ChainSession(Base):
    __tablename__ = "chain_sessions"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(8), unique=True, index=True, default=new_code)
    topic: Mapped[str] = mapped_column(String(200))
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    mode: Mapped[str] = mapped_column(String(16), default="group")
    visibility: Mapped[str] = mapped_column(String(16), default="private")
    max_turns: Mapped[int] = mapped_column(Integer, default=4)
    status: Mapped[str] = mapped_column(String(24), default="reference_pending")
    reference_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_audio: Mapped[str | None] = mapped_column(String(300), nullable=True)
    offline: Mapped[bool] = mapped_column(Boolean, default=False)
    seats: Mapped[list | None] = mapped_column(JSON, nullable=True)
    course: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)

    key_points: Mapped[list[KeyPoint]] = relationship(
        back_populates="session", order_by="KeyPoint.idx", cascade="all, delete-orphan", lazy="selectin")
    turns: Mapped[list[Turn]] = relationship(
        back_populates="session", order_by="Turn.idx", cascade="all, delete-orphan", lazy="selectin")
    repairs: Mapped[list[RepairAttempt]] = relationship(
        back_populates="session", order_by="RepairAttempt.created_at", cascade="all, delete-orphan", lazy="selectin")


class KeyPoint(Base):
    __tablename__ = "key_points"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("chain_sessions.id", ondelete="CASCADE"))
    idx: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    wrong: Mapped[list | None] = mapped_column(JSON, nullable=True)
    session: Mapped[ChainSession] = relationship(back_populates="key_points")


class Turn(Base):
    __tablename__ = "turns"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("chain_sessions.id", ondelete="CASCADE"))
    idx: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    display_name: Mapped[str] = mapped_column(String(80))
    is_ai: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_style: Mapped[str | None] = mapped_column(String(32), nullable=True)
    planted_change: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_mode: Mapped[str] = mapped_column(String(8), default="text")
    audio_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    transcript: Mapped[str] = mapped_column(Text)
    transcription_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcription_concerns: Mapped[str | None] = mapped_column(Text, nullable=True)
    lang: Mapped[str | None] = mapped_column(String(8), nullable=True)
    translation: Mapped[str | None] = mapped_column(Text, nullable=True)
    analysed_by: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)

    session: Mapped[ChainSession] = relationship(back_populates="turns")
    changes: Mapped[list[ConceptChange]] = relationship(
        back_populates="turn", cascade="all, delete-orphan", lazy="selectin")


class ConceptChange(Base):
    __tablename__ = "concept_changes"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    turn_id: Mapped[str] = mapped_column(ForeignKey("turns.id", ondelete="CASCADE"))
    key_point_id: Mapped[str] = mapped_column(ForeignKey("key_points.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16))
    evidence: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    auto_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    verdict_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    turn: Mapped[Turn] = relationship(back_populates="changes")


class RepairAttempt(Base):
    __tablename__ = "repair_attempts"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("chain_sessions.id", ondelete="CASCADE"))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(24))
    text: Mapped[str] = mapped_column(Text)
    audio_path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    results: Mapped[list] = mapped_column(JSON, default=list)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    session: Mapped[ChainSession] = relationship(back_populates="repairs")


class XPEvent(Base):
    __tablename__ = "xp_events"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    session_id: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(32))
    points: Mapped[int] = mapped_column(Integer)
    ref_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, primary_key=True, default=now, index=True)


class Interview(Base):
    __tablename__ = "interviews"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    mode: Mapped[str] = mapped_column(String(24))
    topic: Mapped[str] = mapped_column(String(200))
    target_gap: Mapped[str | None] = mapped_column(Text, nullable=True)
    pressure: Mapped[bool] = mapped_column(Boolean, default=False)
    offline: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default="active")
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # the room whose key point this record holds a copy of, so that deleting the room deletes it
    source_session: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    turns: Mapped[list[InterviewTurn]] = relationship(
        order_by="InterviewTurn.idx", cascade="all, delete-orphan", lazy="selectin")


class InterviewTurn(Base):
    __tablename__ = "interview_turns"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    interview_id: Mapped[str] = mapped_column(ForeignKey("interviews.id", ondelete="CASCADE"))
    idx: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Challenge(Base):
    __tablename__ = "challenges"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(24), default="detective")
    topic: Mapped[str] = mapped_column(String(200))
    source_fact: Mapped[str] = mapped_column(Text)
    planted_statement: Mapped[str] = mapped_column(Text)
    error_explanation: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    offline: Mapped[bool] = mapped_column(Boolean, default=False)
    # the room whose key point this record holds a copy of, so that deleting the room deletes it
    source_session: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class CalibrationAnswer(Base):
    __tablename__ = "calibration_answers"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    topic: Mapped[str] = mapped_column(String(60))
    question_id: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[int] = mapped_column(Integer)
    correct: Mapped[bool] = mapped_column(Boolean, default=False)
    course_id: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class SocraticTalk(Base):
    __tablename__ = "socratic_talks"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    lesson: Mapped[str] = mapped_column(String(32))
    step: Mapped[str] = mapped_column(String(16))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="active")
    messages: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class ConfidenceRecord(Base):
    __tablename__ = "confidence_records"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    topic: Mapped[str] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(24))
    question: Mapped[str] = mapped_column(Text, default="")
    points: Mapped[list] = mapped_column(JSON, default=list)
    bank_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confidence: Mapped[int] = mapped_column(Integer)
    accuracy: Mapped[float] = mapped_column(Float)
    marked_by: Mapped[str] = mapped_column(String(32), default="rules")
    ref_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    offline: Mapped[bool] = mapped_column(Boolean, default=False)
    course_id: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    statuses: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # the room whose key point this record holds a copy of, so that deleting the room deletes it
    source_session: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, index=True)


class Course(Base):
    __tablename__ = "courses"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    join_code: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    org_id: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class CourseMember(Base):
    __tablename__ = "course_members"
    __table_args__ = (UniqueConstraint("course_id", "user_id"),)
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    course_id: Mapped[str] = mapped_column(String(16), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    current: Mapped[bool] = mapped_column(Boolean, default=True)
    joined_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class Organisation(Base):
    __tablename__ = "organisations"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120))
    invite_code: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    subscription_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    billing_event_at: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class OrgMember(Base):
    __tablename__ = "org_members"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    org_id: Mapped[str] = mapped_column(String(16), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(12), default="lecturer")
    joined_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class Practice(Base):
    __tablename__ = "practice_items"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    mode: Mapped[str] = mapped_column(String(8))
    topic: Mapped[str] = mapped_column(String(200))
    question: Mapped[str] = mapped_column(Text)
    points: Mapped[list] = mapped_column(JSON, default=list)
    bank_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confidence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="active")
    history: Mapped[list] = mapped_column(JSON, default=list)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    offline: Mapped[bool] = mapped_column(Boolean, default=False)
    # the room whose key point this record holds a copy of, so that deleting the room deletes it
    source_session: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class ConsentRecord(Base):
    __tablename__ = "consent_records"
    scope: Mapped[str] = mapped_column(String(64), primary_key=True)
    names: Mapped[list] = mapped_column(JSON, default=list)
    providers: Mapped[list] = mapped_column(JSON, default=list)
    given_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class GameDoc(Base):
    __tablename__ = "game_docs"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class EgressLog(Base):
    __tablename__ = "egress_log"
    id: Mapped[str] = mapped_column(String(16), primary_key=True, default=new_id)
    scope: Mapped[str] = mapped_column(String(64), index=True)
    service: Mapped[str] = mapped_column(String(32))
    purpose: Mapped[str] = mapped_column(String(120))
    bytes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, primary_key=True, default=now)


ADDED_COLUMNS = {
    "users": {"auth_sub": "VARCHAR(128)", "email": "VARCHAR(254)"},
    "chain_sessions": {"offline": "BOOLEAN NOT NULL DEFAULT FALSE", "seats": "JSON", "course": "VARCHAR(80)"},
    "key_points": {"wrong": "JSON"},
    "turns": {"lang": "VARCHAR(8)", "translation": "TEXT"},
    "concept_changes": {"auto_status": "VARCHAR(16)", "verdict_reason": "TEXT"},
    "interviews": {"offline": "BOOLEAN NOT NULL DEFAULT FALSE", "source_session": "VARCHAR(16)"},
    "challenges": {"offline": "BOOLEAN NOT NULL DEFAULT FALSE", "source_session": "VARCHAR(16)"},
    "confidence_records": {"course_id": "VARCHAR(16)", "statuses": "JSON", "source_session": "VARCHAR(16)"},
    "practice_items": {"source_session": "VARCHAR(16)"},
    "calibration_answers": {"course_id": "VARCHAR(16)"},
}


def _add_missing_columns(conn) -> None:
    inspector = inspect(conn)
    for table, columns in ADDED_COLUMNS.items():
        existing = {c["name"] for c in inspector.get_columns(table)}
        for name, sql_type in columns.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))
    conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_auth_sub ON users (auth_sub)"))
    for table in ("confidence_records", "calibration_answers"):
        conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_course_id ON {table} (course_id)"))


HYPERTABLES = ("egress_log", "xp_events")


def _make_hypertables(conn) -> None:
    if conn.dialect.name != "postgresql":
        return
    if not conn.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'")).scalar():
        return
    for table in HYPERTABLES:
        try:
            with conn.begin_nested():
                conn.execute(text(f"SELECT create_hypertable('{table}', 'created_at', "
                                  "if_not_exists => TRUE, migrate_data => TRUE)"))
        except SQLAlchemyError as e:
            log.warning("%s stays a plain table (%s)", table, type(e).__name__)


async def _prepare(target: AsyncEngine) -> None:
    async with target.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_columns)
        await conn.run_sync(_make_hypertables)


async def init_db() -> None:
    global engine, tiger_error
    if settings.tiger_url and not reachable(settings.tiger_url):
        tiger_error = "unreachable"
        log.warning("Tiger Cloud is unreachable; using the local database instead")
    elif settings.tiger_url:
        candidate = None
        try:
            candidate = _make_engine(settings.tiger_url)
            await _prepare(candidate)
        except Exception as e:
            tiger_error = type(e).__name__
            log.warning("Tiger Cloud is unavailable (%s); using the local database instead", tiger_error)
            if candidate is not None:
                await candidate.dispose()
        else:
            engine, tiger_error = candidate, None
            SessionLocal.configure(bind=engine)
            return
    if not settings.tiger_url and not reachable(settings.database_url):
        print("Database host unreachable, using local SQLite instead")
        engine = _make_engine(f"sqlite+aiosqlite:///{BACKEND_DIR / 'whisper.db'}")
        SessionLocal.configure(bind=engine)
    await _prepare(engine)


def backend_name() -> str:
    return engine.url.drivername


async def hypertables() -> list[str]:
    if engine.dialect.name != "postgresql":
        return []
    async with engine.connect() as conn:
        if not await conn.scalar(text("SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'")):
            return []
        rows = await conn.execute(text("SELECT hypertable_name FROM timescaledb_information.hypertables"))
        return sorted(r[0] for r in rows if r[0] in HYPERTABLES)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as db:
        yield db
