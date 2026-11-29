from __future__ import annotations

import logging
from urllib.parse import quote_plus

import httpx

from .. import datalog
from ..ai.llm import structured
from ..ai.schemas import TutorNotes
from ..config import settings
from ..db import ChainSession, Turn

log = logging.getLogger(__name__)

SYSTEM = """You are a friendly university tutor. During peer study a student's explanation lost or \
changed some key points. Write short, encouraging notes: what changed, the correct idea in simple \
terms, points to remember, one check question, and a YouTube search query. Plain text, no markdown."""


async def tutor_pack(session: ChainSession, turn: Turn) -> dict:
    kp_text = {kp.id: kp.text for kp in session.key_points}
    issues = [c for c in turn.changes if c.status != "retained"]
    issue_lines = "\n".join(f"- {kp_text[c.key_point_id]} -> {c.status}: {c.note}" for c in issues)

    notes, _ = await structured(
        "interview", SYSTEM,
        f"TOPIC: {session.topic}\nREFERENCE:\n{session.reference_text}\n\nSTUDENT SAID:\n{turn.transcript}\n\n"
        f"ISSUES:\n{issue_lines or 'none'}",
        TutorNotes,
    )
    if notes is None:
        notes = TutorNotes(
            headline=f"Let's re-check: {session.topic}",
            explanation=(f"Your version: {turn.transcript}\n\nThe lecturer's explanation: {session.reference_text}\n\n"
                         "Small word changes (move vs produce, release vs create) can change the science, "
                         "so compare the key verbs and directions."),
            key_points=[kp_text[c.key_point_id] for c in issues] or [kp.text for kp in session.key_points],
            check_question="Can you explain the idea again, keeping every key point?",
            youtube_query=f"{session.topic} explained",
        )

    return {
        "turn_id": turn.id,
        "speaker": turn.display_name,
        "notes": notes.model_dump(exclude={"youtube_query"}),
        "videos": await search_youtube(notes.youtube_query),
        "voice_agent_available": settings.voice_agent_enabled and datalog.cloud_allowed("elevenlabs"),

        "agent_variables": {
            "student_name": turn.display_name,
            "topic": session.topic,
            "student_claim": turn.transcript,
            "correct_fact": "; ".join(kp_text[c.key_point_id] for c in issues) or (session.reference_text or ""),
            "misconception_summary": "; ".join(c.note for c in issues if c.note) or "Some detail was lost.",
            "lecture_source": (session.reference_text or "")[:2000],
        },
    }


async def search_youtube(query: str, limit: int = 3) -> list[dict]:
    if settings.youtube_api_key and datalog.cloud_allowed("youtube"):
        try:
            await datalog.record("youtube", "tutor video search", len(query.encode()))
            async with httpx.AsyncClient(timeout=8) as client:
                r = await client.get("https://www.googleapis.com/youtube/v3/search", params={
                    "part": "snippet", "q": query, "type": "video", "maxResults": limit,
                    "safeSearch": "strict", "relevanceLanguage": "en", "key": settings.youtube_api_key,
                })
                r.raise_for_status()
                return [{"title": i["snippet"]["title"], "channel": i["snippet"].get("channelTitle"),
                         "url": f"https://www.youtube.com/watch?v={i['id']['videoId']}"}
                        for i in r.json().get("items", [])]
        except (httpx.HTTPError, KeyError, TypeError, ValueError, datalog.DataLogUnavailable) as e:
            log.warning("YouTube search failed: %s", e)
    return [{"title": f'Search YouTube: "{q}"', "channel": None,
             "url": f"https://www.youtube.com/results?search_query={quote_plus(q)}"}
            for q in (query, f"{query} for beginners")]
