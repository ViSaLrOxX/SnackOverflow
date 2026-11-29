from unittest.mock import AsyncMock, patch

import pytest

from app.config import settings
from app.routers.common import voice

from .conftest import ok


REFERENCE = "Plants need water to grow and light to make sugars."
RECORDING = {"audio": ("recording.wav", b"recorded speech", "audio/wav")}


def make_room(client, owner, offline=False):
    room = ok(client.post("/api/sessions", json={
        "owner_id": owner, "topic": "Plant growth", "max_turns": 3, "offline": offline,
    }))
    return f"/api/sessions/{room['code']}"


def open_chain(client, url, owner):
    ok(client.put(url + "/key-points", json={"user_id": owner, "key_points": [REFERENCE]}))


def test_stale_handoff_rejects_an_answer_before_writing(client, make_user, monkeypatch):
    owner, first, second = (make_user() for _ in range(3))
    url = make_room(client, owner, offline=True)
    ok(client.post(url + "/reference", data={"user_id": owner, "text": REFERENCE}))
    open_chain(client, url, owner)
    indexes = [ok(client.get(url + "/handoff", params={"user_id": person}))["turn_index"]
               for person in (first, second)]
    assert indexes == [0, 0]
    first_turn = ok(client.post(url + "/turns", data={"user_id": first, "turn_index": 0, "text": REFERENCE}))
    transcribe = AsyncMock(side_effect=AssertionError("A stale recording must not be transcribed"))
    monkeypatch.setattr(voice, "transcribe", transcribe)
    rejected = client.post(url + "/turns", data={
        "user_id": second, "turn_index": indexes[1], "consent": True, "text": REFERENCE,
    }, files=RECORDING)
    assert rejected.status_code == 409
    assert "Hear the latest whisper" in rejected.json()["detail"]
    transcribe.assert_not_awaited()
    assert client.post(url + "/turns", data={"user_id": second, "text": REFERENCE}).status_code == 422
    refreshed = ok(client.get(url + "/handoff", params={"user_id": second}))
    assert refreshed["turn_index"] == 1
    second_turn = ok(client.post(url + "/turns", data={
        "user_id": second, "turn_index": refreshed["turn_index"], "text": REFERENCE,
    }))
    assert (first_turn["index"], second_turn["index"]) == (0, 1)


def test_room_scans_obey_offline_policy_and_owner(client, make_user):
    owner, outsider = (make_user() for _ in range(2))
    offline_code = make_room(client, owner, offline=True).rsplit("/", 1)[-1]
    online_code = make_room(client, owner).rsplit("/", 1)[-1]
    files = {"file": ("notes.txt", (" ".join([REFERENCE] * 8)).encode(), "text/plain")}
    data = {"user_id": owner, "web_consent": True}
    with patch("app.wc.uploadscan.crawl", return_value=([], "stub search")) as crawl:
        result = ok(client.post("/api/scan", data={**data, "room_code": offline_code}, files=files))
        assert result["text"]
        assert "This room is offline" in next(stage["note"] for stage in result["stages"] if stage["stage"] == "web search")
        assert client.post("/api/scan", data={**data, "room_code": offline_code, "user_id": outsider},
                           files=files).status_code == 403
        crawl.assert_not_called()
        ok(client.post("/api/scan", data={**data, "room_code": online_code}, files=files))
        crawl.assert_called_once()


def test_offline_reference_and_turn_keep_audio_without_cloud(client, setting, make_user):
    setting(elevenlabs_api_key="test-only")
    assert ok(client.get("/api/health"))["speech_to_text"]
    owner, learner = make_user(), make_user()
    url = make_room(client, owner, offline=True)
    data = {"user_id": owner, "text": REFERENCE}
    with patch("app.routers.common.voice._scribe", new_callable=AsyncMock) as scribe:
        refused = client.post(url + "/reference", data=data, files=RECORDING)
        assert refused.status_code == 400
        room = ok(client.post(url + "/reference", data={**data, "consent": True}, files=RECORDING))
        assert client.get(room["reference_audio_url"]).content == b"recorded speech"
        open_chain(client, url, owner)
        handoff = ok(client.get(url + "/handoff", params={"user_id": learner}))
        assert handoff["transcript"] == REFERENCE
        accepted = ok(client.post(url + "/turns", data={
            "user_id": learner, "text": REFERENCE, "consent": True, "turn_index": handoff["turn_index"],
        }, files=RECORDING))
        assert client.get(accepted["audio_url"]).content == b"recorded speech"
        scribe.assert_not_awaited()
    assert ok(client.get(url + "/data-log", params={"user_id": owner})) == []


@pytest.mark.parametrize("outcome", ["transcribed", "fallback", "empty", "unavailable"])
def test_interview_audio_is_used_with_consent_and_never_saved(client, make_user, monkeypatch, outcome):
    user = make_user()
    interview = ok(client.post("/api/interviews", json={"user_id": user, "mode": "behavioural"}))
    url = f"/api/interviews/{interview['id']}"
    states = {
        "transcribed": (REFERENCE, None),
        "fallback": voice.VoiceUnavailable("Transcription unavailable"),
        "empty": ("", None),
        "unavailable": voice.VoiceUnavailable("Transcription unavailable"),
    }
    result = states[outcome]
    transcribe = AsyncMock(side_effect=result) if isinstance(result, Exception) else AsyncMock(return_value=result)
    monkeypatch.setattr(voice, "transcribe", transcribe)
    assert client.post(url + "/answer", data={"user_id": user}, files=RECORDING).status_code == 400
    transcribe.assert_not_awaited()
    assert client.post(url + "/answer", data={"user_id": user, "consent": True},
                       files={"audio": ("unsupported.txt", b"text", "text/plain")}).status_code == 400
    transcribe.assert_not_awaited()
    data = {"user_id": user, "consent": True}
    if outcome != "unavailable":
        data["text"] = REFERENCE
    response = client.post(url + "/answer", data=data, files=RECORDING)
    transcribe.assert_awaited_once_with(b"recorded speech", "recording.wav")
    finished = ok(client.post(url + "/end", json={"user_id": user}))
    if outcome in ("empty", "unavailable"):
        assert response.status_code == (422 if outcome == "empty" else 503)
        assert finished["turns"] == []
    else:
        assert response.is_success
        assert finished["turns"][0]["answer"] == REFERENCE
    assert not (settings.storage_dir / f"interview-{interview['id']}").exists()


def test_interview_provider_failure_does_not_save_audio(client, make_user, monkeypatch):
    import httpx

    user = make_user()
    interview = ok(client.post("/api/interviews", json={"user_id": user, "mode": "behavioural"}))
    monkeypatch.setattr(voice, "transcribe", AsyncMock(side_effect=httpx.ConnectError("unavailable")))
    refused = client.post(f"/api/interviews/{interview['id']}/answer",
                          data={"user_id": user, "consent": True}, files=RECORDING)
    assert refused.status_code == 502
    assert not (settings.storage_dir / f"interview-{interview['id']}").exists()
