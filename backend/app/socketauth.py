from __future__ import annotations

import asyncio
import json

from fastapi import WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from . import allowlist, auth, websession
from .config import settings

TOKEN_WAIT = 10.0


async def signed_in(ws: WebSocket) -> bool:
    claims = websession.read(ws)
    if claims is not None:
        base = settings.base_url
        origin = ws.headers.get("origin")
        return (not origin or origin in {base, *settings.cors_origins}) and await allowlist.permitted(claims, None)
    try:
        message = json.loads(await asyncio.wait_for(ws.receive_text(), TOKEN_WAIT))
        token = str(message["token"])
        claims = await run_in_threadpool(auth.verify_token, token)
    except (asyncio.TimeoutError, WebSocketDisconnect, ValueError, KeyError, TypeError, auth.AuthError):
        return False
    return await allowlist.permitted(claims, token)
