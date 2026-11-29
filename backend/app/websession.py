from __future__ import annotations

import secrets
import time
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection

from . import allowlist, auth
from .config import settings

router = APIRouter(prefix="/auth", tags=["sign-in"])

COOKIE = "wc_session"
PENDING = "wc_login"
LIFETIME = 8 * 3600
_tokens: dict[str, tuple[str, float]] = {}


def _secure() -> bool:
    url = urlsplit(settings.base_url)
    return url.scheme == "https" or url.hostname not in ("localhost", "127.0.0.1", "::1")


def _sign(data: dict) -> str:
    return jwt.encode(data, settings.session_secret, algorithm="HS256")


def _unsign(value: str | None, kind: str) -> dict | None:
    if not value:
        return None
    try:
        data = jwt.decode(value, settings.session_secret, algorithms=["HS256"], options={"require": ["exp"]})
    except jwt.PyJWTError:
        return None
    return data if data.get("kind") == kind else None


def _set(response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(name, value, max_age=max_age, path="/", httponly=True, samesite="lax", secure=_secure())


def read(request: HTTPConnection) -> dict | None:
    return _unsign(request.cookies.get(COOKIE), "session") if settings.server_sign_in else None


def same_site(request: Request) -> bool:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return True
    if request.headers.get("sec-fetch-site") == "cross-site":
        return False
    origin = request.headers.get("origin")
    base = urlsplit(settings.base_url)
    return not origin or origin in {f"{base.scheme}://{base.netloc}", *settings.cors_origins}


def _require_enabled() -> None:
    if not settings.server_sign_in:
        raise HTTPException(404, "Server sign-in is not configured")


def _back(fragment: str) -> str:
    return f"{settings.base_url}/{fragment if fragment.startswith('#/') else ''}"


def _failed(reason: str, status: int = 401) -> HTMLResponse:
    safe = "".join(c for c in reason if c.isalnum() or c in " .,-_'()")[:200]
    return HTMLResponse(f'<p>Sign in failed: {safe}.</p><p><a href="/auth/login">Try again</a></p>', status)


@router.get("/login")
async def login(to: str = "#/") -> RedirectResponse:
    _require_enabled()
    state, nonce = secrets.token_hex(16), secrets.token_hex(16)
    query = {"response_type": "code", "client_id": settings.auth0_client_id,
             "redirect_uri": f"{settings.base_url}/auth/callback", "scope": "openid profile email",
             "state": state, "nonce": nonce}
    if settings.auth0_audience:
        query["audience"] = settings.auth0_audience
    response = RedirectResponse(f"https://{settings.auth0_domain}/authorize?{urlencode(query)}", 302)
    pending = {"kind": "pending", "state": state, "nonce": nonce, "to": to[:200], "exp": int(time.time()) + 600}
    _set(response, PENDING, _sign(pending), 600)
    return response


def _verify_id_token(token: str, nonce: str) -> dict:
    key = auth._jwks_client().get_signing_key_from_jwt(token).key
    claims = jwt.decode(token, key, algorithms=["RS256"], audience=settings.auth0_client_id,
                        issuer=f"https://{settings.auth0_domain}/", options={"require": ["exp", "iat", "sub"]})
    if claims.get("nonce") != nonce:
        raise jwt.InvalidTokenError("nonce mismatch")
    return claims


async def _exchange(code: str) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(f"https://{settings.auth0_domain}/oauth/token", data={
            "grant_type": "authorization_code", "client_id": settings.auth0_client_id,
            "client_secret": settings.auth0_client_secret, "code": code,
            "redirect_uri": f"{settings.base_url}/auth/callback"})
        r.raise_for_status()
        return r.json()


@router.get("/callback", response_model=None)
async def callback(request: Request, code: str | None = None, state: str | None = None):
    _require_enabled()
    pending = _unsign(request.cookies.get(PENDING), "pending")
    if pending is None:
        return _failed("the sign in took too long, start again")
    if not state or not secrets.compare_digest(state.encode(), pending["state"].encode()):
        return _failed("state mismatch")
    if not code:
        return _failed(request.query_params.get("error_description") or "no code returned")
    try:
        tokens = await _exchange(code)
        claims = await run_in_threadpool(_verify_id_token, tokens["id_token"], pending["nonce"])
    except (httpx.HTTPError, jwt.PyJWTError, KeyError, ValueError) as e:
        return _failed(f"the sign in could not be verified ({type(e).__name__})")
    if not await allowlist.permitted(claims, None):
        return _failed("this account is not on the allowed list", 403)
    expires = min(int(claims["exp"]), int(time.time()) + LIFETIME)
    sid = secrets.token_urlsafe(24)
    access = tokens.get("access_token")
    if access and settings.auth0_audience:
        for old in [k for k, v in _tokens.items() if v[1] < time.time()]:
            _tokens.pop(old, None)
        _tokens[sid] = (access, expires)
    session = {"kind": "session", "sid": sid, "sub": claims["sub"], "exp": expires,
               "name": claims.get("name") or claims.get("nickname") or "", "email": claims.get("email") or "",
               "email_verified": claims.get("email_verified") is True}
    response = RedirectResponse(_back(pending.get("to", "")), 302)
    _set(response, COOKIE, _sign(session), max(0, expires - int(time.time())))
    response.delete_cookie(PENDING, path="/")
    return response


@router.get("/me")
async def me(request: Request) -> JSONResponse:
    _require_enabled()
    session = read(request)
    if session is None or not await allowlist.permitted(session, None):
        return JSONResponse({"detail": "Sign in required"}, 401)
    return JSONResponse({"name": session["name"], "email": session["email"]})


@router.get("/token")
async def agent_token(request: Request) -> JSONResponse:
    _require_enabled()
    session = read(request)
    if session is None or not await allowlist.permitted(session, None):
        return JSONResponse({"detail": "Sign in required"}, 401)
    held = _tokens.get(session["sid"])
    if not held or held[1] < time.time():
        return JSONResponse({"detail": "No agent token; set AUTH0_AUDIENCE and sign in again"}, 404)
    return JSONResponse({"access_token": held[0]}, headers={"Cache-Control": "no-store"})


@router.get("/logout")
async def logout(request: Request) -> RedirectResponse:
    _require_enabled()
    session = read(request)
    if session:
        _tokens.pop(session["sid"], None)
    query = urlencode({"client_id": settings.auth0_client_id, "returnTo": settings.base_url})
    response = RedirectResponse(f"https://{settings.auth0_domain}/v2/logout?{query}", 302)
    response.delete_cookie(COOKIE, path="/")
    return response
