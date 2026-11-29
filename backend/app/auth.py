from __future__ import annotations

import contextvars
from functools import lru_cache

import jwt
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import allowlist
from .config import settings

_claims: contextvars.ContextVar[dict | None] = contextvars.ContextVar("auth_claims", default=None)

PUBLIC_PATHS = {"/api/health", "/api/billing/webhook"}


class AuthError(Exception):
    pass


@lru_cache(maxsize=1)
def _jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"https://{settings.auth0_domain}/.well-known/jwks.json", cache_keys=True)


def verify_token(token: str) -> dict:
    if not settings.auth0_audience:
        raise AuthError("this server accepts browser sign-in only (AUTH0_AUDIENCE is not set)")
    try:
        key = _jwks_client().get_signing_key_from_jwt(token).key
        return jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=settings.auth0_audience,
            issuer=f"https://{settings.auth0_domain}/",
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.PyJWTError as e:
        raise AuthError(str(e)) from e


def current_claims() -> dict | None:
    return _claims.get()


def bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    return header[7:].strip() if header.lower().startswith("bearer ") else None


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        from . import websession

        if (not settings.auth_enabled or request.method == "OPTIONS"
                or not request.url.path.startswith("/api/") or request.url.path in PUBLIC_PATHS):
            return await call_next(request)

        claims: dict | None
        bearer = bearer_token(request)
        if bearer is not None:
            try:
                claims = await run_in_threadpool(verify_token, bearer)
            except AuthError as e:
                return JSONResponse({"detail": f"Invalid token: {e}"}, status_code=401,
                                    headers={"WWW-Authenticate": 'Bearer error="invalid_token"'})
        else:
            claims = websession.read(request)
            if claims is None:
                return JSONResponse({"detail": "Sign in required"}, status_code=401,
                                    headers={"WWW-Authenticate": "Bearer"})
            if not websession.same_site(request):
                return JSONResponse({"detail": "This request did not come from the app"}, status_code=403)
        if not await allowlist.permitted(claims, bearer):
            return JSONResponse({"detail": "This account is not on the allowed list"}, status_code=403)

        token = _claims.set(claims)
        try:
            return await call_next(request)
        finally:
            _claims.reset(token)
