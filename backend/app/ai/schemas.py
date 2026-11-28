from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ConceptStatus = Literal["retained", "partial", "omitted", "distorted"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExtractedKeyPoints(_Strict):
    key_points: list[str] = Field(description="3-6 short, essential, independently checkable claims")


class KeyPointResult(_Strict):
    key_point_index: int = Field(description="0-based index of the key point")
    status: ConceptStatus
    evidence: str = Field(description="Exact words from the transcript that express this point, or empty")
    note: str = Field(description="One sentence on what changed; empty if retained")


class TurnAnalysis(_Strict):
    results: list[KeyPointResult]
    transcription_concerns: str = Field(
        description="Words that look like speech-to-text errors rather than conceptual errors; empty if none")
    summary: str = Field(description="One or two encouraging sentences for the speaker")


class ReplayLine(_Strict):
    narration: str = Field(description="Spoken narration, e.g. 'At the second recording, moving heat became producing heat.'")
    question: str = Field(description="One targeted question about the difference")


class DoppelgangerTurn(_Strict):
    text: str = Field(description="The AI participant's spoken paraphrase, 1-2 sentences")
    planted_change: str = Field(description="What was deliberately changed, revealed during feedback")


class TutorNotes(_Strict):
    headline: str
    explanation: str = Field(description="2-4 short paragraphs, plain text")
    key_points: list[str]
    check_question: str
    youtube_query: str


class InterviewQuestion(_Strict):
    question: str
    focus: str = Field(description="What this question assesses")


class InterviewFeedback(_Strict):
    clarity: int = Field(description="1-5")
    relevance: int = Field(description="1-5")
    reasoning: int = Field(description="1-5")
    technical_accuracy: int = Field(description="1-5")
    strengths: list[str]
    improvements: list[str]
    targeted_exercise: str
    follow_up_question: str


class DetectiveCase(_Strict):
    planted_statement: str = Field(description="A plausible statement containing exactly one misconception")
    error_explanation: str = Field(description="What is wrong and the correct idea")


class DetectiveVerdict(_Strict):
    found_error: bool
    explained_correctly: bool
    feedback: str


class Translation(_Strict):
    translation: str = Field(description="English translation that keeps the meaning exactly, even if it is wrong")
    uncertain: bool = Field(description="True if any part was unclear or could be mistranscribed")
    reason: str = Field(description="Why it is uncertain, or empty")


class GuideReply(_Strict):
    reply: str = Field(description="At most three sentences")
