from __future__ import annotations

from ..ai.llm import structured
from ..ai.schemas import DetectiveCase, DetectiveVerdict
from . import heuristics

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

    swaps = heuristics.flips(fact, planted)
    words = heuristics.tokens(answer)
    if swaps:
        found = any(new in words for _, new in swaps)
        correct = any(old in words for old, _ in swaps)
    else:
        found = bool((heuristics.tokens(planted) - heuristics.tokens(fact)) & words)
        correct = heuristics.judge_key_point(fact, answer)[0] == "retained"
    found = found or "wrong" in answer.lower()
    return DetectiveVerdict(
        found_error=found, explained_correctly=correct,
        feedback="Nice detective work!" if found and correct else f"Look again. Hint: {explanation}",
    ).model_dump()
