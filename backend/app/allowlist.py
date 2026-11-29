from __future__ import annotations

import hashlib
import time

import httpx

from .config import settings

_cache: dict[str, tuple[float, dict]] = {}


async def _userinfo(token: str) -> dict:
    key = hashlib.sha256(token.encode()).hexdigest()
    hit = _cache.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(f"https://{settings.auth0_domain}/userinfo", headers={"Authorization": f"Bearer {token}"})
        r.raise_for_status()
        info = r.json()
    if len(_cache) > 500:
        _cache.clear()
    _cache[key] = (time.monotonic() + 300, info)
    return info


async def permitted(claims: dict, token: str | None) -> bool:
    return not settings.auth0_allowed_emails or await _verified_in(claims, token, settings.auth0_allowed_emails)


async def may_lecture(claims: dict, token: str | None) -> bool:
    return not settings.auth0_lecturer_emails or await _verified_in(claims, token, settings.auth0_lecturer_emails)


async def _verified_in(claims: dict, token: str | None, emails: frozenset[str]) -> bool:
    info = claims
    if token and not (claims.get("email") and "email_verified" in claims):
        try:
            info = await _userinfo(token)
        except (httpx.HTTPError, ValueError):
            return False
        if info.get("sub") != claims.get("sub"):
            return False
    email = str(info.get("email") or "").strip().lower()
    return info.get("email_verified") is True and email in emails
