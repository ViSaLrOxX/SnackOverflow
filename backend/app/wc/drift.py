from __future__ import annotations

import re
from collections import Counter

from .judge import sentence_list
from .textutil import content


PATTERNS = ("omit", "oversimplify", "wrong_assumption", "jargon", "sceptic")

JARGON = {"heat": "thermal energy", "moves": "effects the transport of", "move": "transport", "uses": "utilises",
          "use": "utilise", "cold": "low-enthalpy", "warm": "high-enthalpy", "makes": "synthesises",
          "air": "ambient medium"}


def pick_sentences(notes: str, count: int = 4) -> list[str]:
    sents = [s for s in sentence_list(re.sub(r"\s+", " ", notes)) if 5 <= len(s.split()) <= 40]
    seen, unique = set(), []
    for s in sents:
        key = " ".join(s.lower().split()).rstrip(".!?")
        if key not in seen:
            seen.add(key)
            unique.append(s)
    if len(unique) < 2:
        raise ValueError("Paste at least two different full sentences of lecture notes (5 to 40 words each)")
    freq = Counter(stem for s in unique for _, stem in content(s))
    scored = []
    for i, s in enumerate(unique):
        found = {st for _, st in content(s)}
        if found:
            scored.append((sum(freq[x] for x in found) / (len(found) ** 0.5), i, s))
    scored.sort(key=lambda t: (-t[0], t[1]))
    chosen = sorted(scored[: max(2, min(count, len(scored)))], key=lambda t: t[1])
    return [s for _, _, s in chosen]


def key_point(sentence: str, limit: int) -> str:
    """A sentence as a key point, cut at a word boundary when it is over the limit."""
    s = sentence.rstrip(".!?")
    if len(s) <= limit:
        return s
    head = s[:limit + 1]
    return (head.rsplit(" ", 1)[0] if " " in head else s[:limit]).rstrip(" ,;:")


def drift(previous: str, pattern: str) -> tuple[str, str]:
    sents = sentence_list(previous) or [previous]
    if pattern == "oversimplify":
        words = sents[0].split()
        return " ".join(words[:8]).rstrip(".,") + ".", "Dropped detail and kept only the headline."
    if pattern == "omit":
        if len(sents) > 1:
            return " ".join(sents[:-1]), "Left out the last idea: %s" % sents[-1]
        cut = re.split(r",| and ", sents[0], maxsplit=1)[0]
        return cut.rstrip(".") + ".", "Left out everything after the first clause."
    if pattern == "jargon":
        words = []
        for w in previous.split():
            core = w.lower().strip(".,")
            words.append(JARGON[core] + (w[-1] if w[-1] in ".," else "") if core in JARGON else w)
        return " ".join(words) + " This follows from the second law.", "Replaced plain words with heavy jargon."
    if pattern == "wrong_assumption":
        return (previous.rstrip(".") + ". This always works at any temperature.",
                "Planted an unsupported claim: it always works.")
    if pattern == "sceptic":
        opening = " ".join(sents[0].split()[:6]).rstrip(".,")
        return ("I am not sure. Does it really work that way? %s." % opening,
                "Replied with doubt instead of an explanation.")
    raise ValueError("Unknown pattern: " + pattern)
