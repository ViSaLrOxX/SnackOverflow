from __future__ import annotations

import re

from ..ai.llm import structured
from ..ai.schemas import DetectiveCase, DetectiveVerdict
from ..wc import judge as wording
from ..wc.content import CASES
from . import heuristics

_VERDICT = re.compile(r"\b(?:wrong|incorrect|false|mistake|mistaken|error|myth|misconception)\b")
_REFUTES = re.compile(rf"{_VERDICT.pattern}|\b(?:not|no|never|instead|rather|actually|cannot|isnt|arent|doesnt|dont|wont)\b")

CASE_SYSTEM = """Write a Misconception Detective case. Take the correct FACT and produce one plausible \
statement about the same topic that contains exactly one common misconception. Also explain the error \
and the correct idea. Example: "Resistors consume current in a series circuit" -> current is conserved; \
resistors dissipate energy."""

VERDICT_SYSTEM = """Mark a Misconception Detective answer. Did the learner identify the planted error, \
and did they explain the correct idea? Give short, encouraging feedback."""


async def new_case(topic: str, fact: str) -> tuple[str, str]:
    result, _ = await structured("interview", CASE_SYSTEM, f"TOPIC: {topic}\nFACT: {fact}", DetectiveCase)
    if result:
        return result.planted_statement, result.error_explanation
    planted, change = heuristics.plant_error(fact)
    return planted, f"{change} The correct statement is: {fact}"


async def judge(topic: str, fact: str, planted: str, explanation: str, answer: str) -> dict:
    result, provider = await structured(
        "interview", VERDICT_SYSTEM,
        f"TOPIC: {topic}\nCORRECT FACT: {fact}\nPLANTED STATEMENT: {planted}\n"
        f"ERROR EXPLANATION: {explanation}\n\nLEARNER ANSWER: {answer}",
        DetectiveVerdict,
    )
    if result:
        return {**result.model_dump(), "marked_by": provider or "ai"}

    found, correct = offline_marks(fact, planted, answer)
    return DetectiveVerdict(
        found_error=found, explained_correctly=correct,
        feedback="Nice detective work!" if found and correct else f"Look again. Hint: {explanation}",
    ).model_dump()


def _flat(text: str) -> str:
    return " ".join(wording.tokens(text))


def offline_marks(fact: str, planted: str, answer: str) -> tuple[bool, bool]:
    """(found the planted error, explained the correct idea) using wording rules only.

    Repeating the planted statement, asserting it, or saying only "that's wrong" earns nothing."""
    flat, echo = _flat(answer), _flat(planted)
    if echo in flat and not _REFUTES.search(flat.replace(echo, " ")):
        return False, False
    known = next((c["wrong"] for c in CASES if c["fact"] == fact), None)
    swaps = heuristics.flips(fact, planted)
    words = heuristics.tokens(answer)

    def asserted(concept: str) -> bool:
        return concept in words and not _denied(answer, concept)

    refuted = bool(_REFUTES.search(flat))
    if swaps:
        repeats_wrong = any(asserted(new) and not asserted(old) for old, new in swaps)
        correct = any(asserted(old) for old, _ in swaps) and not repeats_wrong
        named = any(new in words for _, new in swaps)
        repeats_wrong = repeats_wrong and not _VERDICT.search(flat)
    else:
        named = bool((heuristics.tokens(planted) - heuristics.tokens(fact)) & words)
        repeats_wrong = named and not refuted
        correct = heuristics.judge_key_point(fact, answer, known)[0] == "retained" and not repeats_wrong
    about_it = bool(words & heuristics.tokens(planted))
    found = correct or (about_it and (named or refuted) and not repeats_wrong)
    return found, correct


def _denied(answer: str, concept: str) -> bool:
    """Whether every mention of the concept follows a negation ("it is not consumed")."""
    mentions = []
    for clause in re.split(r"[.!?;,]|\b(?:but|because|whereas|while)\b", answer, flags=re.IGNORECASE):
        said = wording.tokens(clause)
        for i, word in enumerate(said):
            if concept in heuristics.tokens(word):
                before = said[max(0, i - 3):i]
                mentions.append(any(t in wording.NEG or t == "wont" for t in before))
    return bool(mentions) and all(mentions)
