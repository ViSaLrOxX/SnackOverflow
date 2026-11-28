from __future__ import annotations

import re

from ..wc.socratic_lessons import LESSONS

NEGATIONS = ("not", "no", "never", "dont", "doesnt", "cant", "cannot", "isnt", "arent", "wont", "nor", "without")
UNSURE = ("dont know", "no idea", "not sure", "idk", "unsure", "i guess", "help", "stuck", "confused")
MAX_ATTEMPTS = 3


def normalise(text: str) -> str:
    text = text.lower().replace("'", "").replace("\u2019", "")
    return re.sub(r"[^a-z0-9 ]+", " ", text).strip()


def _find(text: str, pattern: str) -> list[int]:
    return [m.start() for m in re.finditer(re.escape(pattern), text)]


def _negated(text: str, start: int) -> bool:
    before = text[max(0, start - 24):start].split()
    return any(word in NEGATIONS for word in before[-3:])


def matches(text: str, pattern: str | tuple, ignore_negation: bool = True) -> bool:
    if isinstance(pattern, tuple):
        return all(matches(text, p, ignore_negation) for p in pattern)
    hits = _find(text, pattern)
    if ignore_negation:
        return bool(hits)
    return any(not _negated(text, h) for h in hits)


def lesson_list() -> list[dict]:
    return [{"id": lesson["id"], "topic": lesson["topic"], "title": lesson["title"]} for lesson in LESSONS.values()]


def opening(lesson_id: str) -> tuple[str, str]:
    lesson = LESSONS[lesson_id]
    key = lesson["start"]
    return key, lesson["steps"][key]["ask"]


def _move(lesson: dict, step: dict, prefix: str) -> tuple[str, str, bool]:
    key = step["next"]
    target = lesson["steps"][key]
    if "close" in target:
        return f"{prefix} {target['close']}".strip(), key, True
    return f"{prefix} {target['ask']}".strip(), key, False


def respond(lesson_id: str, step_key: str, attempts: int, reply: str) -> dict:
    lesson = LESSONS[lesson_id]
    step = lesson["steps"][step_key]
    text = normalise(reply)
    if not text:
        return {"tutor": f"Take a guess, even a rough one. {step['ask']}", "step": step_key,
                "attempts": attempts, "done": False}

    if any(matches(text, p) for p in step["good"]):
        message, key, done = _move(lesson, step, step["good_reply"])
        return {"tutor": message, "step": key, "attempts": 0, "done": done}

    unsure = any(phrase in text for phrase in UNSURE)
    if not unsure:
        for trap in step["traps"]:
            if any(matches(text, p, ignore_negation=False) for p in trap["match"]):
                same = trap["goto"] == step_key
                tries = attempts + 1 if same else 0
                if tries >= MAX_ATTEMPTS:
                    break
                return {"tutor": trap["reply"], "step": trap["goto"], "attempts": tries, "done": False}

    tries = attempts + 1
    if tries >= MAX_ATTEMPTS:
        message, key, done = _move(lesson, step, f"Let's put it together. {step['reveal']}")
        return {"tutor": message, "step": key, "attempts": 0, "done": done}
    return {"tutor": f"Not there yet, and that is fine. {step['hint']}", "step": step_key,
            "attempts": tries, "done": False}
