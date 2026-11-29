from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import select

from .config import settings
from .db import ConsentRecord, EgressLog, SessionLocal

log = logging.getLogger(__name__)
_scope: ContextVar[tuple[str, bool]] = ContextVar("datalog_scope", default=("general", False))
_agent: ContextVar[bool] = ContextVar("agent_request", default=False)


def from_agent() -> bool:
    return _agent.get()


class MarkAgentRequests:

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        headers = dict(scope.get("headers") or [])
        token = _agent.set(headers.get(b"x-whisper-client") == b"agent")
        try:
            await self.app(scope, receive, send)
        finally:
            _agent.reset(token)


@contextmanager
def scope(name: str, offline: bool = False) -> Iterator[None]:
    token = _scope.set((name, offline or _scope.get()[1]))
    try:
        yield
    finally:
        _scope.reset(token)


_consent: dict[str, set[str]] = {}


def set_consent(name: str, providers: list[str] | None) -> None:
    if providers is None:
        _consent.pop(name, None)
    else:
        _consent[name] = set(providers)


async def load_consents() -> None:
    async with SessionLocal() as db:
        rows = await db.scalars(select(ConsentRecord))
        _consent.clear()
        for r in rows:
            _consent[r.scope] = set(r.providers or [])


def default_scope(name: str | None) -> None:
    if name and _scope.get()[0] == "general":
        _scope.set((name, _scope.get()[1]))


def cloud_allowed(service: str | None = None) -> bool:
    if settings.offline_only or _scope.get()[1]:
        return False
    if settings.require_cloud_consent and service is not None:
        return service in _consent.get(_scope.get()[0].removeprefix("user:"), ())
    return True


class DataLogUnavailable(RuntimeError):
    pass


async def record(service: str, purpose: str, size: int) -> None:
    try:
        async with SessionLocal() as db:
            db.add(EgressLog(scope=_scope.get()[0], service=service, purpose=purpose[:120], bytes=size))
            await db.commit()
    except Exception as e:
        log.warning("Could not write the data log: %s", e)
        if settings.require_cloud_consent:
            raise DataLogUnavailable("The data log can't be written, so nothing was sent to a cloud service") from e


async def entries(db, *names: str) -> list[dict]:
    rows = await db.scalars(select(EgressLog).where(EgressLog.scope.in_(names)).order_by(EgressLog.created_at))
    return [{"service": r.service, "purpose": r.purpose, "bytes": r.bytes, "at": r.created_at.isoformat()} for r in rows]
