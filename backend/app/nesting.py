from __future__ import annotations

import json
import re
from itertools import accumulate

MAX_DEPTH = 64
MAX_BYTES = 1024 * 1024
TOO_DEEP = {"detail": "the request body is nested too deeply"}
TOO_LARGE = {"detail": "the request body is too large"}

_STRINGS = re.compile(rb'"(?:[^"\\]|\\.)*"')
_BRACKETS = re.compile(rb"[\[\]{}]")


def depth(body: bytes) -> int:
    marks = _BRACKETS.findall(_STRINGS.sub(b"", body))
    return max(accumulate((1 if m in b"[{" else -1 for m in marks), initial=0))


async def refuse(send, status: int, detail: dict) -> None:
    payload = json.dumps(detail).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode())]})
    await send({"type": "http.response.body", "body": payload})


class RefuseDeepJson:

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        headers = dict(scope.get("headers") or [])
        if scope["type"] != "http" or b"json" not in headers.get(b"content-type", b""):
            return await self.app(scope, receive, send)
        messages, body = [], b""
        while True:
            message = await receive()
            messages.append(message)
            body += message.get("body", b"")
            if len(body) > MAX_BYTES:
                return await refuse(send, 413, TOO_LARGE)
            if message["type"] != "http.request" or not message.get("more_body"):
                break
        if depth(body) > MAX_DEPTH:
            return await refuse(send, 422, TOO_DEEP)
        queue = iter(messages)

        async def replay():
            return next(queue, None) or await receive()

        await self.app(scope, replay, send)
