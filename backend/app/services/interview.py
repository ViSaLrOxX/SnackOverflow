from __future__ import annotations

from ..ai.llm import structured
from ..ai.schemas import InterviewFeedback, InterviewQuestion
from ..db import Interview
from ..wc import interview_rules
from ..wc.content import BANK
from . import heuristics

NO_TOPIC = "your degree subject"

MODES = {
    "technical": "a technical interview for a STEM graduate role",
    "behavioural": "a behavioural interview using STAR-style questions",
    "graduate": "a graduate recruitment interview",
    "viva": "an academic viva on the student's subject",
}

QUESTION_SYSTEM = """You are a supportive interviewer running {mode}. Ask ONE question at a time. \
If a TARGET GAP is given, steer the question so the candidate must explain that concept. \
{pressure}"""

FEEDBACK_SYSTEM = """You give formative interview feedback. Score 1-5 for clarity, relevance, \
reasoning and technical accuracy. Be specific and kind. Suggest one targeted exercise based on gaps, \
and one follow-up question that probes deeper. This is practice, not a prediction of hiring outcomes. \
{pressure}"""

PRESSURE = "PRESSURE MODE: be brisk and challenge weak claims, but stay respectful."

FALLBACK_QUESTIONS = {
    "technical": "Explain {topic} to me as if I were a new engineer on your team.",
    "behavioural": "Tell me about a time you had to explain something difficult about {topic} to someone else.",
    "graduate": "Why does {topic} matter, and how would you use it in your first year at work?",
    "viva": "Walk me through the core idea of {topic} and its main limitation.",
}


GENERIC_FOLLOW_UPS = [
    "Can you give a concrete example that supports your last answer?",
    "What would someone who disagrees say, and how would you reply?",
    "Which part of your answer are you least sure of, and why?",
]


def _offline_question(interview: Interview) -> str:
    asked = [t.question for t in interview.turns]
    options = [f"Explain this precisely, in your own words: {interview.target_gap}"] if interview.target_gap else []
    first = FALLBACK_QUESTIONS[interview.mode].format(topic=interview.topic)
    others = [q.format(topic=interview.topic) for q in FALLBACK_QUESTIONS.values()]
    options += [*GENERIC_FOLLOW_UPS, first, *others] if asked else [first]
    unused = next((q for q in options if q not in asked), None)
    return unused or GENERIC_FOLLOW_UPS[len(asked) % len(GENERIC_FOLLOW_UPS)]


def _history(interview: Interview) -> str:
    return "\n".join(f"Q: {t.question}\nA: {t.answer or '(no answer yet)'}" for t in interview.turns)


async def next_question(interview: Interview) -> str:
    system = QUESTION_SYSTEM.format(mode=MODES[interview.mode], pressure=PRESSURE if interview.pressure else "")
    prompt = (f"TOPIC: {interview.topic}\nTARGET GAP: {interview.target_gap or 'none'}\n\n"
              f"SO FAR:\n{_history(interview) or '(start of interview)'}")
    result, _ = await structured("interview", system, prompt, InterviewQuestion)
    if result:
        return result.question
    if interview.topic == NO_TOPIC and not interview.target_gap:
        asked = {t.question for t in interview.turns}
        if interview.turns:
            last = interview.turns[-1]
            follow = (last.feedback or {}).get("follow_up_question")
            if follow and follow not in asked and interview_rules.bank_entry(interview.mode, last.question):
                return follow
        remaining = [q["q"] for q in BANK[interview.mode] if q["q"] not in asked]
        if remaining:
            return remaining[0]
    return _offline_question(interview)


async def feedback(interview: Interview, question: str, answer: str) -> dict:
    system = FEEDBACK_SYSTEM.format(pressure=PRESSURE if interview.pressure else "")
    prompt = (f"MODE: {MODES[interview.mode]}\nTOPIC: {interview.topic}\n"
              f"TARGET GAP: {interview.target_gap or 'none'}\n\nQUESTION: {question}\nANSWER: {answer}")
    result, provider = await structured("interview", system, prompt, InterviewFeedback)
    if result:
        marked = {**result.model_dump(), "marked_by": provider or "ai"}
        for key in ("clarity", "relevance", "reasoning", "technical_accuracy"):
            marked[key] = min(5, max(1, marked[key]))
        return marked

    entry = interview_rules.bank_entry(interview.mode, question)
    if entry:
        keywords, follow = entry["kw"], entry["follow"]
        asked = question
    else:
        asked = interview.target_gap or interview.topic
        keywords, follow = sorted(heuristics.tokens(asked)), "Can you give a concrete example?"
    marks = interview_rules.score(asked, keywords, follow, answer)
    strengths = []
    if marks["covered"]:
        strengths.append("You covered: " + ", ".join(marks["covered"][:4]) + ".")
    if len(answer.split()) >= 15:
        strengths.append("You gave a complete answer.")
    return InterviewFeedback(
        clarity=marks["clarity"], relevance=marks["relevance"], reasoning=marks["reasoning"],
        technical_accuracy=marks["technical_accuracy"], strengths=strengths,
        improvements=marks["notes"] or ["Lead with the key idea first."],
        targeted_exercise=(marks["exercises"] or [
            f"Explain {interview.target_gap or interview.topic} in three sentences, then check it against your notes."])[0],
        follow_up_question=marks["follow_up"],
    ).model_dump()


def average_score(fb: dict) -> float:
    return (fb["clarity"] + fb["relevance"] + fb["reasoning"] + fb["technical_accuracy"]) / 4
