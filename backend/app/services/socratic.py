from __future__ import annotations

import re

from ..wc.socratic_lessons import LESSONS

NEGATIONS = ("not", "no", "never", "dont", "doesnt", "cant", "cannot", "isnt", "arent", "wont", "nor", "without",
             "wouldnt", "couldnt", "shouldnt", "didnt", "hasnt", "havent", "wasnt", "neither", "false", "untrue", "myth")
UNSURE = ("dont know", "no idea", "not sure", "idk", "unsure", "i guess", "help", "stuck", "confused")
MAX_ATTEMPTS = 3


def normalise(text: str) -> str:
    text = text.lower().replace("'", "").replace("\u2019", "")
    return re.sub(r"[^a-z0-9 ]+", " ", text).strip()


SELF_NEGATING = set(NEGATIONS)
CLAUSE_BREAK = re.compile(r"[,;.!?\n]| but | so | because | although | whereas ")


def clauses(text: str) -> list[str]:
    return [c for c in (normalise(part) for part in CLAUSE_BREAK.split(text.lower())) if c]


def _negated(clause: str, end: int, whole: bool) -> bool:
    scope = clause if whole else clause[:end]
    return any(word in NEGATIONS for word in scope.split())


def polarity(parts: list[str], pattern: str | tuple, whole: bool = False) -> str | None:
    needed = pattern if isinstance(pattern, tuple) else (pattern,)
    seen = None
    for clause in parts:
        starts = []
        for item in needed:
            hit = clause.find(item)
            if hit < 0:
                break
            starts.append((hit, item))
        else:
            first = max(h for h, _ in starts)
            self_negating = any(set(item.split()) & SELF_NEGATING for _, item in starts)
            if self_negating or not _negated(clause, first, whole):
                return "pos"
            seen = "neg"
    return seen


def matches(parts: list[str], pattern: str | tuple, whole: bool = False) -> bool:
    return polarity(parts, pattern, whole) == "pos"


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
    parts = clauses(reply)

    def good() -> dict:
        message, key, done = _move(lesson, step, step["good_reply"])
        return {"tutor": message, "step": key, "attempts": 0, "done": done}

    unsure = any(phrase in text for phrase in UNSURE)
    if not unsure:
        for trap in step["traps"]:
            scoped = [c for c in parts if not any(matches([c], e) for e in trap.get("except", ()))]
            if any(matches(scoped, p) for p in trap["match"]):
                same = trap["goto"] == step_key
                tries = attempts + 1 if same else 0
                if tries >= MAX_ATTEMPTS:
                    break
                return {"tutor": trap["reply"], "step": trap["goto"], "attempts": tries, "done": False}

    if any(matches(parts, p, whole=True) for p in step["good"]):
        return good()

    if not unsure and step.get("denial_ok") and any(
            polarity(parts, p) == "neg" for trap in step["traps"] for p in trap["match"]):
        return good()

    tries = attempts + 1
    if tries >= MAX_ATTEMPTS:
        message, key, done = _move(lesson, step, f"Let's put it together. {step['reveal']}")
        return {"tutor": message, "step": key, "attempts": 0, "done": done}
    return {"tutor": f"Not there yet, and that is fine. {step['hint']}", "step": step_key,
            "attempts": tries, "done": False}
