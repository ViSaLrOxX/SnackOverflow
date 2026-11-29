from __future__ import annotations

import asyncio
import sys
from urllib.parse import urlsplit

from . import db as database
from .ai import llm
from .ai.schemas import GuideReply
from .config import settings
from .db import HYPERTABLES, ChainSession, EgressLog, SessionLocal, User, backend_name, hypertables, init_db
from .services import voice

NAMES = [*llm.ORDER, "cohere", "elevenlabs", "storage"]


def scrub(text: str) -> str:
    for name, value in vars(settings).items():
        if value and isinstance(value, str) and name.endswith(("_key", "_token", "_secret")):
            text = text.replace(value, "[key]")
    for url in (settings.database_url, settings.tiger_url):
        password = urlsplit(url).password
        if password:
            text = text.replace(password, "[password]")
    return text


async def check_storage() -> tuple[bool, str]:
    try:
        await init_db()
        async with SessionLocal() as db:
            user = User(name="storage check")
            db.add(user)
            await db.flush()
            room = ChainSession(owner_id=user.id, topic="storage check")
            room.key_points, room.turns, room.repairs = [], [], []
            db.add(room)
            await db.flush()
            row = EgressLog(scope=room.id, service="none", purpose="storage check", bytes=0)
            db.add(row)
            await db.commit()
        async with SessionLocal() as db:
            saved = [await db.get(User, user.id), await db.get(ChainSession, room.id),
                     await db.get(EgressLog, (row.id, row.created_at))]
            found = all(item is not None for item in saved)
            for item in reversed(saved):
                if item is not None:
                    await db.delete(item)
                    await db.flush()
            await db.commit()
    except Exception as e:
        return False, scrub(f"{type(e).__name__}: {e}")[:400]
    if not found:
        return False, "The test rows could not be read back."
    if database.tiger_error:
        return False, f"Tiger Cloud is unavailable ({database.tiger_error}); only the local database works."
    timed = await hypertables()
    plain = [t for t in HYPERTABLES if t not in timed]
    detail = f"{backend_name()} can write, read and delete."
    if backend_name().startswith("postgresql"):
        detail += f" Hypertables: {', '.join(timed) or 'none'}. Plain tables: {', '.join(plain) or 'none'}."
    return True, detail


async def check(provider: str) -> tuple[bool, str]:
    if provider == "storage":
        return await check_storage()
    if settings.offline_only:
        return False, "WHISPER_OFFLINE_ONLY=1 is set, so no call was made."
    await init_db()
    if provider == "cohere":
        if not settings.cohere_api_key:
            return False, "Set COHERE_API_KEY in backend/.env"
        return (True, "Cohere returned an embedding.") if await llm.embed(["ok"]) else (False, "Cohere call failed.")
    if provider == "elevenlabs":
        if not settings.elevenlabs_api_key:
            return False, "Set ELEVENLABS_API_KEY in backend/.env"
        ok = await voice.synthesize("ok")
        return (True, "ElevenLabs returned speech.") if ok else (False, "ElevenLabs refused the request.")
    if not settings.provider_key(provider):
        return False, f"No key for {provider} in backend/.env (see .env.example)"
    try:
        text = await llm._CALLS[provider]("Answer in one word.", 'Reply with {"reply": "ok"}', GuideReply)
        GuideReply.model_validate_json(text or "")
    except Exception as e:
        return False, scrub(f"{type(e).__name__}: {e}")[:400]
    return True, f"{provider} answered."


def main() -> int:
    provider = sys.argv[1] if len(sys.argv) > 1 else "gemini"
    if provider not in NAMES:
        print("Choose one of: " + ", ".join(NAMES))
        return 2
    ok, detail = asyncio.run(check(provider))
    print(("ok: " if ok else "failed: ") + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
