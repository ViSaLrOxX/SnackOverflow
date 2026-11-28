from __future__ import annotations

from ..ai.llm import structured
from ..ai.schemas import DoppelgangerTurn
from . import heuristics

STYLES = {
    "faithful": "paraphrase accurately in simpler words",
    "oversimplify": "oversimplify, dropping important conditions",
    "omit": "leave out one of the key ideas",
    "jargon": "use excessive jargon but keep the meaning",
    "wrong_assumption": "introduce exactly one plausible but incorrect assumption",
    "sceptic": "restate it as a sceptical question that still carries the idea",
}

SYSTEM = """You are an AI participant in a Chinese-whispers study game. You only heard the previous \
person's explanation. Paraphrase it in 1-2 spoken sentences following the STYLE exactly, then state \
what you deliberately changed (empty if nothing)."""


DOPPELGANGER_ORDER = ["oversimplify", "omit", "jargon", "wrong_assumption", "sceptic"]


def _plant(previous: str, wrong_claims: list[str]) -> tuple[str, str]:
    claim = next((c for c in wrong_claims if c.lower() not in previous.lower()), None)
    if claim is None:
        return heuristics.plant_error(previous)
    return f"{previous.rstrip('.!?')}. It works because it {claim}.", f"Planted a wrong claim: it {claim}."


async def ai_turn(topic: str, previous: str, style: str, wrong_claims: list[str] | None = None) -> tuple[str, str]:
    result, _ = await structured(
        "interview", SYSTEM, f"TOPIC: {topic}\nSTYLE: {STYLES[style]}\n\nYOU HEARD:\n{previous}", DoppelgangerTurn)
    if result:
        return result.text, result.planted_change
    fallback = {
        "faithful": lambda t: (t, ""),
        "oversimplify": heuristics.oversimplify,
        "omit": heuristics.omit_last,
        "jargon": heuristics.add_jargon,
        "wrong_assumption": lambda t: _plant(t, wrong_claims or []),
        "sceptic": lambda t: (f"So are you saying that {t[0].lower()}{t[1:].rstrip('.')}?", ""),
    }[style]
    return fallback(previous)
