from __future__ import annotations

import asyncio
from weakref import WeakValueDictionary

from fastapi import WebSocket

SEND_TIMEOUT = 3.0


def named_lock(locks: WeakValueDictionary[str, asyncio.Lock], name: str) -> asyncio.Lock:
    lock = locks.get(name)
    if lock is None:
        lock = locks[name] = asyncio.Lock()
    return lock


class Hub:
    def __init__(self) -> None:
        self.sockets: dict[str, set[WebSocket]] = {}
        self.locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    def lock(self, code: str) -> asyncio.Lock:
        return named_lock(self.locks, code)

    def connect(self, code: str, ws: WebSocket) -> None:
        self.sockets.setdefault(code, set()).add(ws)

    def disconnect(self, code: str, ws: WebSocket) -> None:
        listening = self.sockets.get(code)
        if listening is not None:
            listening.discard(ws)
            if not listening:
                del self.sockets[code]

    async def broadcast(self, code: str, event: str, data: dict) -> None:
        async def send(ws: WebSocket) -> None:
            try:
                await asyncio.wait_for(ws.send_json({"event": event, "data": data}), SEND_TIMEOUT)
            except Exception:
                self.disconnect(code, ws)

        await asyncio.gather(*[send(ws) for ws in list(self.sockets.get(code, ()))])


hub = Hub()
