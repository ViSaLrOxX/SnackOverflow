from __future__ import annotations

import shutil
from pathlib import Path

from ..config import settings
from ..db import new_id

ALLOWED = {".webm", ".mp3", ".wav", ".m4a", ".ogg", ".mp4"}
MAX_BYTES = 15 * 1024 * 1024


def audio_suffix(data: bytes, filename: str | None) -> str:
    suffix = Path(filename or "audio.webm").suffix.lower() or ".webm"
    if suffix not in ALLOWED:
        raise ValueError(f"Unsupported audio type {suffix}")
    if len(data) > MAX_BYTES:
        raise ValueError("Audio file too large (max 15 MB)")
    return suffix


def save_audio(session_id: str, data: bytes, filename: str | None) -> str:
    suffix = audio_suffix(data, filename)
    folder = settings.storage_dir / session_id
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{new_id()}{suffix}"
    (folder / name).write_bytes(data)
    return f"{session_id}/{name}"


def resolve(rel_path: str) -> Path | None:
    root = settings.storage_dir.resolve()
    try:
        path = (root / rel_path).resolve()
        if root not in path.parents or not path.is_file():
            return None
    except (OSError, ValueError):
        return None
    return path


def delete_file(rel_path: str) -> None:
    path = resolve(rel_path)
    if path is not None:
        path.unlink(missing_ok=True)


def delete_session_files(session_id: str) -> None:
    shutil.rmtree(settings.storage_dir / session_id, ignore_errors=True)


def media_url(rel_path: str | None) -> str | None:
    return f"/api/media/{rel_path}" if rel_path else None
