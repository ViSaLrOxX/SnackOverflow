from __future__ import annotations

import json
import re
from itertools import accumulate

MAX_DEPTH = 64
MESSAGE = {"detail": "the request body is nested too deeply"}

_STRINGS = re.compile(rb'"(?:[^"\\]|\\.)*"')
_BRACKETS = re.compile(rb"[\[\]{}]")


def depth(body: bytes) -> int:
    marks = _BRACKETS.findall(_STRINGS.sub(b"", body))
    return max(accumulate((1 if m in b"[{" else -1 for m in marks), initial=0))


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
            if message["type"] != "http.request" or not message.get("more_body"):
                break
        if depth(body) > MAX_DEPTH:
            payload = json.dumps(MESSAGE).encode()
            await send({"type": "http.response.start", "status": 422,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(payload)).encode())]})
            return await send({"type": "http.response.body", "body": payload})
        queue = iter(messages)

        async def replay():
            return next(queue, None) or await receive()

        await self.app(scope, replay, send)
