from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx

from .config import settings

API = "https://api.elevenlabs.io"


def tool(name: str, description: str, props: dict | None = None, timeout: int = 20, mode: str = "immediate") -> dict:
    spec = {"type": "client", "name": name, "description": description, "expects_response": True,
            "response_timeout_secs": timeout, "execution_mode": mode}
    if props:
        spec["parameters"] = {"type": "object", "properties": props, "required": list(props)}
    return spec


def prop(kind: str, description: str, **extra) -> dict:
    return {"type": kind, "description": description, **extra}


def agent_payload(name: str, prompt: str, first_message: str, tool_ids: list[str], placeholders: dict) -> dict:
    return {
        "name": name,
        "conversation_config": {
            "agent": {
                "first_message": first_message,
                "language": "en",
                "prompt": {"prompt": prompt, "llm": settings.elevenlabs_agent_llm, "tool_ids": tool_ids},
                "dynamic_variables": {"dynamic_variable_placeholders": placeholders},
            },
            "tts": {"voice_id": settings.elevenlabs_voice_id, "model_id": "eleven_flash_v2",
                    "stability": settings.elevenlabs_stability, "similarity_boost": settings.elevenlabs_similarity,
                    "speed": settings.elevenlabs_speed},
        },
        "platform_settings": {"auth": {"enable_auth": True},
                              "privacy": {"record_voice": False, "delete_audio": True}},
    }


TUNING = ("stability", "similarity_boost", "speed")


def fingerprint(tools: list[dict], payload: dict) -> str:
    tts = {k: v for k, v in payload["conversation_config"]["tts"].items() if k not in TUNING}
    stable = {**payload, "conversation_config": {**payload["conversation_config"], "tts": tts}}
    raw = json.dumps([tools, stable, hashlib.sha256(settings.elevenlabs_api_key.encode()).hexdigest()],
                     sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def saved_agent_id(path: Path, override: str, current: str) -> str | None:
    if override:
        return override
    try:
        saved = json.loads(path.read_text())
        return saved["agent_id"] if saved.get("fingerprint") == current else None
    except (OSError, ValueError, KeyError, AttributeError):
        return None


async def post(client: httpx.AsyncClient, path: str, body: dict, field: str) -> str:
    r = await client.post(f"{API}{path}", headers={"xi-api-key": settings.elevenlabs_api_key}, json=body)
    r.raise_for_status()
    value = r.json().get(field)
    if not value:
        raise ValueError(f"ElevenLabs returned no {field}")
    return value


async def create_agent(tools: list[dict], build: Callable[[list[str]], dict], path: Path, current: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        ids = [await post(client, "/v1/convai/tools", {"tool_config": t}, "id") for t in tools]
        made = await post(client, "/v1/convai/agents/create", build(ids), "agent_id")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"agent_id": made, "tool_ids": ids, "fingerprint": current}))
    return made


async def run_setup(label: str, ready: str, recreate: bool, found: Callable[[], str | None],
                    create: Callable[[], Awaitable[str]]) -> int:
    if not settings.elevenlabs_enabled:
        print("failed: set ELEVENLABS_API_KEY and leave WHISPER_OFFLINE_ONLY empty")
        return 1
    try:
        made = (None if recreate else found()) or await create()
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(f"{API}/v1/convai/conversation/get-signed-url", params={"agent_id": made},
                                 headers={"xi-api-key": settings.elevenlabs_api_key})
            r.raise_for_status()
    except (httpx.HTTPError, ValueError, OSError) as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        print(f"failed: could not set up the {label} ({type(e).__name__}{f' {status}' if status else ''})")
        return 1
    print(f"ok: {ready} ready ({made}); a private conversation link was issued. Restart the backend.")
    return 0
