"""Removes interview recordings saved by earlier builds. Interviews now keep only the words.

    python -m app.purge_interview_recordings            list the folders
    python -m app.purge_interview_recordings --delete   delete them
"""
from __future__ import annotations

import argparse
import shutil

from .config import settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.purge_interview_recordings",
                                     description="Remove interview recordings saved by earlier builds.")
    parser.add_argument("--delete", action="store_true", help="delete them; without this they are only listed")
    delete = parser.parse_args(argv).delete
    folders = sorted(p for p in settings.storage_dir.glob("interview-*") if p.is_dir() and not p.is_symlink())
    files = 0
    for folder in folders:
        held = sum(1 for p in folder.rglob("*") if p.is_file())
        files += held
        print(f"{folder}  ({held} file(s))")
        if delete:
            shutil.rmtree(folder)
    if not folders:
        print(f"No interview recordings under {settings.storage_dir}")
    elif delete:
        print(f"Deleted {files} file(s) in {len(folders)} folder(s).")
    else:
        print(f"{files} file(s) in {len(folders)} folder(s). Nothing was deleted. Add --delete to remove them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
