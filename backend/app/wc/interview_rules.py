from __future__ import annotations

from .content import BANK
from .judge import sentence_list
from .textutil import stem, stems, tokens

CONNECT = {"because", "therefore", "so", "since", "however", "which", "means", "thus", "hence", "while"}
FILLER = {"um", "uh", "erm", "like", "basically", "actually", "literally"}


def clarity(text: str) -> dict:
    sents = sentence_list(text) or [text]
    words = tokens(text)
    return {"words": len(words), "average_sentence_words": round(len(words) / len(sents), 1),
            "filler_words": sum(1 for w in words if w in FILLER)}


def bank_entry(mode: str, question: str) -> dict | None:
    return next((q for q in BANK.get(mode, []) if q["q"] == question), None)


def score(question: str, keywords: list[str], follow_up: str, text: str) -> dict:
    words = tokens(text)
    seen = set(words)
    cl = clarity(text)
    clear = 5
    if cl["average_sentence_words"] > 28:
        clear -= 2
    elif cl["average_sentence_words"] < 5:
        clear -= 1
    clear -= min(2, cl["filler_words"] // 2)
    if cl["words"] < 12:
        clear -= 1
    asked = set(stems(question))
    relevance = max(1, min(5, round(1 + len(asked & set(stems(text))) / max(len(asked), 1) * 8)))
    links = len(CONNECT & seen)
    reasoning = max(1, min(5, 1 + links + (1 if cl["words"] >= 40 else 0)))
    all_stems = {stem(w) for w in words}
    hit = [k for k in keywords if stem(k) in all_stems]
    miss = [k for k in keywords if k not in hit]
    accuracy = max(1, min(5, round(1 + 4 * len(hit) / max(1, len(keywords)))))
    notes = []
    if cl["filler_words"]:
        notes.append("Cut filler words (%d found)." % cl["filler_words"])
    if links == 0:
        notes.append("Link your points with because or therefore to show reasoning.")
    if miss:
        notes.append("Not covered: " + ", ".join(miss[:4]) + ".")
    return {"clarity": max(1, clear), "relevance": relevance, "reasoning": reasoning, "technical_accuracy": accuracy,
            "covered": hit, "missed": miss, "notes": notes,
            "exercises": ["Explain %s in one sentence of your own." % k for k in miss[:2]],
            "follow_up": follow_up}
