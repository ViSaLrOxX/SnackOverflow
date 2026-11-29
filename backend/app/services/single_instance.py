"""Only one server process may use a data folder at a time.

Room locks, recorded cloud consent, live updates and rate limits are all held in memory, so a second worker
would accept the same turn twice, miss a consent withdrawal and not pass on live updates."""
from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

LOCK_NAME = ".server.lock"
MESSAGE = ("Another Whisper Chain backend is already using {folder}. Run exactly one backend process: start uvicorn "
           "with --workers 1, unset WEB_CONCURRENCY, and stop any other copy.")

_held: dict[Path, list[int]] = {}


class AlreadyRunning(RuntimeError):
    pass


def _lock(fd: int) -> None:
    """Take an exclusive lock without waiting. The operating system drops it when the process ends."""
    if sys.platform == "win32":
        import msvcrt
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def single_instance(folder: Path) -> Iterator[None]:
    path = (folder / LOCK_NAME).resolve()
    held = _held.get(path)
    if held is None:
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _lock(fd)
        except OSError as e:
            os.close(fd)
            raise AlreadyRunning(MESSAGE.format(folder=folder)) from e
        held = _held[path] = [fd, 0]
    held[1] += 1
    try:
        yield
    finally:
        held[1] -= 1
        if not held[1]:
            del _held[path]
            os.close(held[0])
