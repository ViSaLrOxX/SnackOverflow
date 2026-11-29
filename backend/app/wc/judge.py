from __future__ import annotations

import re

from .textutil import NEG, STOP, stem, stems, tokens


def parse_key_point(line: str) -> tuple[str, list[str]]:
    body, *rest = re.split(r"\|\s*wrong\s*:", line.strip(), maxsplit=1, flags=re.IGNORECASE)
    wrong = [w.strip() for w in rest[0].split(",") if w.strip()] if rest else []
    return body.strip(), wrong


def wrong_present(text: str, phrase: str) -> bool:
    seq = [stem(w) for w in tokens(text) if w not in STOP]
    sub = stems(phrase)
    n = len(sub)
    if n == 0:
        return False
    return any(seq[i:i + n] == sub and not any(t in NEG for t in seq[max(0, i - 2):i])
               for i in range(len(seq) - n + 1))


def negated_keywords(text: str, keywords: set[str]) -> list[tuple[str, list[str]]]:
    flagged, plain = [], set()
    for sentence in re.split(r"[.!?;\n]+", text):
        toks = tokens(sentence)
        for i, word in enumerate(toks):
            k = stem(word)
            if k in keywords:
                window = toks[max(0, i - 2):i]
                if any(t in NEG for t in window):
                    flagged.append((word, k, window))
                else:
                    plain.add(k)
    return [(word, window) for word, k, window in flagged if k not in plain]


def sentence_list(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def closest_sentence(text: str, point: set[str], tokenise) -> str:
    best, best_score = "", 0
    for sentence in sentence_list(text):
        score = len(point & tokenise(sentence))
        if score > best_score:
            best, best_score = sentence, score
    return best


def verified(quote: str | None, transcript: str) -> bool | None:
    if not quote or not quote.strip():
        return None
    def flat(s):
        return re.sub(r"\s+", " ", s.lower()).strip(" .\"'“”")
    return flat(quote) in flat(transcript)


def cosine(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    da = sum(x * x for x in a) ** 0.5
    db = sum(y * y for y in b) ** 0.5
    return num / (da * db) if da and db else 0.0
