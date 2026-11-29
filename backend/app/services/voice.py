from __future__ import annotations

import base64
import logging
from pathlib import Path

import httpx

from .. import datalog
from ..config import settings

log = logging.getLogger(__name__)
API = "https://api.elevenlabs.io/v1"


class VoiceUnavailable(RuntimeError):
    pass


MIME = {".webm": "audio/webm", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4",
        ".ogg": "audio/ogg", ".mp4": "audio/mp4"}
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta"


async def transcribe(audio: bytes, filename: str) -> tuple[str, float | None]:
    if not datalog.cloud_allowed():
        raise VoiceUnavailable("This room is offline, so recordings aren't sent for transcription. Type the text too.")
    if not settings.stt_enabled:
        raise VoiceUnavailable("Speech-to-text needs ELEVENLABS_API_KEY or GEMINI_API_KEY; send text instead.")
    if settings.elevenlabs_enabled and datalog.cloud_allowed("elevenlabs"):
        try:
            return await _scribe(audio, filename)
        except httpx.HTTPError as e:
            if not (settings.provider_key("gemini") and datalog.cloud_allowed("gemini")):
                raise
            log.warning("ElevenLabs transcription failed, trying Gemini: %s", type(e).__name__)
    if not (settings.provider_key("gemini") and datalog.cloud_allowed("gemini")):
        raise VoiceUnavailable("Recordings are not sent for transcription without consent. Type the text too.")
    return await _gemini_transcribe(audio, filename), None


async def _scribe(audio: bytes, filename: str) -> tuple[str, float | None]:
    await datalog.record("elevenlabs", "speech to text", len(audio))
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            f"{API}/speech-to-text",
            headers={"xi-api-key": settings.elevenlabs_api_key},
            data={"model_id": settings.elevenlabs_stt_model},
            files={"file": (filename, audio)},
        )
        r.raise_for_status()
        body = r.json()
    return body.get("text", "").strip(), body.get("language_probability")


async def _gemini_transcribe(audio: bytes, filename: str) -> str:
    await datalog.record("gemini", "speech to text", len(audio))
    mime = MIME.get(Path(filename).suffix.lower(), "audio/webm")
    body = {"contents": [{"parts": [
        {"text": "Transcribe this spoken explanation exactly. Return only the words spoken."},
        {"inline_data": {"mime_type": mime, "data": base64.b64encode(audio).decode()}}]}]}
    models = [m for m in dict.fromkeys([settings.gemini_model, settings.gemini_fallback_model]) if m]
    async with httpx.AsyncClient(timeout=90) as client:
        for i, model in enumerate(models):
            r = await client.post(f"{GEMINI_API}/models/{model}:generateContent",
                                  headers={"x-goog-api-key": settings.gemini_api_key}, json=body)
            if r.status_code == 404 and i < len(models) - 1:
                continue
            r.raise_for_status()
            try:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            except (KeyError, IndexError, TypeError, ValueError) as e:
                raise VoiceUnavailable("Gemini returned no transcript; type the text instead.") from e
    raise VoiceUnavailable("No transcription model is configured")


def voice_settings() -> dict:
    return {"stability": settings.elevenlabs_stability, "similarity_boost": settings.elevenlabs_similarity,
            "style": settings.elevenlabs_style, "use_speaker_boost": True, "speed": settings.elevenlabs_speed}


async def synthesize(text: str) -> bytes | None:
    if not (settings.tts_enabled and datalog.cloud_allowed("elevenlabs")):
        return None
    try:
        await datalog.record("elevenlabs", "text to speech", len(text.encode()))
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(
                f"{API}/text-to-speech/{settings.elevenlabs_voice_id}",
                params={"output_format": "mp3_44100_128"},
                headers={"xi-api-key": settings.elevenlabs_api_key},
                json={"text": text, "model_id": settings.elevenlabs_tts_model, "voice_settings": voice_settings()},
            )
            r.raise_for_status()
            return r.content
    except (httpx.HTTPError, datalog.DataLogUnavailable) as e:
        log.warning("ElevenLabs TTS failed: %s", e)
        return None


async def agent_signed_url() -> str:
    if not settings.voice_agent_enabled:
        raise VoiceUnavailable("Set ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID")
    return await signed_url(settings.elevenlabs_agent_id, "live voice tutor session")


async def signed_url(agent_id: str, purpose: str, size: int = 0) -> str:
    if not datalog.cloud_allowed("elevenlabs"):
        raise VoiceUnavailable("Record consent for ElevenLabs before starting a voice conversation")
    await datalog.record("elevenlabs", purpose, size)
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(
            f"{API}/convai/conversation/get-signed-url",
            params={"agent_id": agent_id},
            headers={"xi-api-key": settings.elevenlabs_api_key},
        )
        r.raise_for_status()
        return r.json()["signed_url"]
