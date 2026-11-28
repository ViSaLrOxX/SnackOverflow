from __future__ import annotations

import asyncio

from fastapi import WebSocket


class Hub:
    def __init__(self) -> None:
        self.sockets: dict[str, set[WebSocket]] = {}
        self.locks: dict[str, asyncio.Lock] = {}

    def lock(self, code: str) -> asyncio.Lock:
        return self.locks.setdefault(code, asyncio.Lock())

    def connect(self, code: str, ws: WebSocket) -> None:
        self.sockets.setdefault(code, set()).add(ws)

    def disconnect(self, code: str, ws: WebSocket) -> None:
        self.sockets.get(code, set()).discard(ws)

    async def broadcast(self, code: str, event: str, data: dict) -> None:
        for ws in list(self.sockets.get(code, ())):
            try:
                await ws.send_json({"event": event, "data": data})
            except Exception:
                self.disconnect(code, ws)


hub = Hub()
