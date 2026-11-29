import re
from collections import Counter

from . import arena
from .evidence import sentence_list
from .textutil import content

PATTERN_ORDER = ("omission", "oversimplification", "incorrect_assumption", "jargon", "sceptical_question")


def pick_sentences(notes, count=4):
    sents = [s for s in sentence_list(re.sub(r"\s+", " ", notes)) if 5 <= len(s.split()) <= 40]
    seen, unique = set(), []
    for s in sents:
        k = " ".join(s.lower().split()).rstrip(".!?")
        if k not in seen:
            seen.add(k)
            unique.append(s)
    if len(sents) < 2:
        raise ValueError("paste at least two full sentences of lecture notes")
    sents = unique
    freq = Counter(stem for s in sents for _, stem in content(s))
    scored = []
    for i, s in enumerate(sents):
        stems = {st for _, st in content(s)}
        if not stems:
            continue
        scored.append((sum(freq[x] for x in stems) / (len(stems) ** 0.5), i, s))
    scored.sort(key=lambda t: (-t[0], t[1]))
    chosen = sorted(scored[: max(2, min(count, len(scored)))], key=lambda t: t[1])
    return [s for _, _, s in chosen]


KEY_POINT_LIMIT = 200


def shorten(sentence, limit=KEY_POINT_LIMIT):
    """A sentence as a key point, cut at a word boundary when it is over the limit."""
    s = sentence.rstrip(".!?")
    if len(s) <= limit:
        return s
    head = s[:limit + 1]
    return (head.rsplit(" ", 1)[0] if " " in head else s[:limit]).rstrip(" ,;:")


def key_point_lines(sentences):
    return "\n".join(shorten(s) for s in sentences)


def build_chain(sentences, students, points):
    lecturer = " ".join(sentences)
    texts = [lecturer]
    notes = []
    for i in range(students):
        pattern = PATTERN_ORDER[i % len(PATTERN_ORDER)]
        text, note = arena.make_ai_text(texts[-1], pattern, points)
        texts.append(text)
        notes.append({"step": i + 1, "pattern": pattern, "note": note})
    return texts, notes
