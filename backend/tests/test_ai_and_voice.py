import asyncio
import base64
import io
from types import SimpleNamespace

import httpx
import pytest

from app import datalog
from app.ai import llm
from app.ai.schemas import GuideReply
from app.services import realtime, storage, voice
from app.wc import net

from .conftest import ok


class Failing(Exception):
    def __init__(self, code):
        super().__init__(f"code {code}")
        self.code = code


@pytest.fixture(autouse=True)
def no_cached_clients():
    llm._clients.clear()
    yield
    llm._clients.clear()


def test_provider_order(setting):
    setting(openai_api_key="o", groq_api_key="g", cloudflare_api_token="t", cloudflare_account_id="")
    assert llm.available_providers() == ["openai", "groq"]
    setting(cloudflare_account_id="acc")
    assert llm.available_providers() == ["openai", "groq", "cloudflare"]
    assert llm._candidates("interview") == ["openai", "groq", "cloudflare"]
    setting(offline_only=True)
    assert llm.available_providers() == []


def test_structured_falls_through_to_a_working_provider(run, setting, monkeypatch):
    setting(gemini_api_key="g", openai_api_key="o", anthropic_api_key="a", groq_api_key="q", mistral_api_key="m")

    async def broken(*_):
        raise RuntimeError("down")

    async def silent(*_):
        return None

    async def garbled(*_):
        return "not json"

    async def good(*_):
        return '{"reply": "fine"}'

    for name, call in (("gemini", broken), ("openai", silent), ("anthropic", garbled), ("groq", good)):
        monkeypatch.setitem(llm._CALLS, name, call)
    result, provider = run(llm.structured, "analysis", "s", "p", GuideReply)
    assert (result.reply, provider) == ("fine", "groq")
    for name in ("groq", "mistral"):
        monkeypatch.setitem(llm._CALLS, name, silent)
    assert run(llm.structured, "analysis", "s", "p", GuideReply) == (None, None)


def test_structured_respects_offline_and_consent(run, setting, consent, monkeypatch):
    setting(gemini_api_key="g", openai_api_key="o")
    used = []

    async def good(*_):
        used.append(1)
        return '{"reply": "fine"}'

    monkeypatch.setitem(llm._CALLS, "openai", good)

    async def offline():
        with datalog.scope("room", offline=True):
            return await llm.structured("analysis", "s", "p", GuideReply)

    assert run(offline) == (None, None) and not used
    setting(require_cloud_consent=True)
    consent("room-consent", ["openai"])

    async def consented():
        with datalog.scope("room-consent"):
            return await llm.structured("analysis", "s", "p", GuideReply)

    assert run(consented)[1] == "openai"


def gemini_client(replies, seen):
    async def generate_content(model, contents, config):
        seen.append(model)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(text=reply)

    return SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))


def test_gemini_uses_the_fallback_model_only_when_missing(run, setting, monkeypatch):
    from google import genai

    setting(gemini_api_key="g", gemini_model="first", gemini_fallback_model="second")
    seen = []
    replies = [Failing(404), "text"]
    monkeypatch.setattr(genai, "Client", lambda api_key: gemini_client(replies, seen))
    assert run(llm._gemini, "s", "p", GuideReply) == "text"
    assert seen == ["first", "second"]
    llm._clients["gemini"] = gemini_client([Failing(500)], seen)
    with pytest.raises(Failing):
        run(llm._gemini, "s", "p", GuideReply)
    setting(gemini_model="", gemini_fallback_model="")
    assert run(llm._gemini, "s", "p", GuideReply) is None


def test_openai_and_anthropic(run, setting, monkeypatch):
    import anthropic
    import openai

    outputs = [GuideReply(reply="yes"), None]

    async def parse(**_):
        return SimpleNamespace(output_parsed=outputs.pop(0))

    monkeypatch.setattr(openai, "AsyncOpenAI", lambda api_key: SimpleNamespace(responses=SimpleNamespace(parse=parse)))
    assert '"yes"' in run(llm._openai, "s", "p", GuideReply)
    assert run(llm._openai, "s", "p", GuideReply) is None

    stops = ["refusal", "end_turn"]

    async def create(**_):
        return SimpleNamespace(stop_reason=stops.pop(0), content=[
            SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text="{}")])

    monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda api_key: SimpleNamespace(
        beta=SimpleNamespace(messages=SimpleNamespace(create=create))))
    assert run(llm._anthropic, "s", "p", GuideReply) is None
    assert run(llm._anthropic, "s", "p", GuideReply) == "{}"


@pytest.mark.parametrize("provider", ["groq", "mistral", "openrouter", "cloudflare"])
def test_openai_compatible_providers(provider, run, setting, web):
    setting(groq_api_key="k1", mistral_api_key="k2", openrouter_api_key="k3", cloudflare_api_token="k4",
            cloudflare_account_id="acc")
    web.on("chat/completions", body={"choices": [{"message": {"content": '```json\n{"reply": "ok"}\n```'}}]})
    assert run(llm._CALLS[provider], "s", "p", GuideReply) == '{"reply": "ok"}'
    assert web.calls[-1].headers["authorization"].startswith("Bearer k")
    web.on("chat/completions", body={"choices": [{"message": {"content": "  "}}]})
    assert run(llm._CALLS[provider], "s", "p", GuideReply) is None


def test_cohere_embeddings(run, setting, web):
    assert run(llm.embed, ["a"]) is None
    setting(cohere_api_key="c")
    web.on("/v2/embed", body={"embeddings": {"float": [[1.0]]}})
    assert run(llm.embed, ["a"]) == [[1.0]]
    assert run(llm.embed, ["a", "b"]) is None
    web.on("/v2/embed", body={})
    assert run(llm.embed, ["a"]) is None
    web.on("/v2/embed", status=500, body={})
    assert run(llm.embed, ["a"]) is None


def test_transcription_routes(run, setting, web, consent):
    with pytest.raises(voice.VoiceUnavailable, match="needs ELEVENLABS"):
        run(voice.transcribe, b"x", "a.webm")

    async def offline():
        with datalog.scope("r", offline=True):
            await voice.transcribe(b"x", "a.webm")

    with pytest.raises(voice.VoiceUnavailable, match="offline"):
        run(offline)
    setting(elevenlabs_api_key="e")
    web.on("speech-to-text", body={"text": " hello ", "language_probability": 0.9})
    assert run(voice.transcribe, b"x", "a.webm") == ("hello", 0.9)
    web.on("speech-to-text", status=500, body={})
    with pytest.raises(httpx.HTTPStatusError):
        run(voice.transcribe, b"x", "a.webm")
    setting(gemini_api_key="g", gemini_model="one", gemini_fallback_model="two")
    web.on("one:generateContent", status=404, body={})
    web.on("two:generateContent", body={"candidates": [{"content": {"parts": [{"text": " words "}]}}]})
    assert run(voice.transcribe, b"x", "a.mp3") == ("words", None)
    assert web.sent()["contents"][0]["parts"][1]["inline_data"] == {
        "mime_type": "audio/mpeg", "data": base64.b64encode(b"x").decode()}
    web.on("two:generateContent", body={"candidates": []})
    with pytest.raises(voice.VoiceUnavailable, match="no transcript"):
        run(voice.transcribe, b"x", "a.mp3")
    setting(gemini_model="", gemini_fallback_model="")
    with pytest.raises(voice.VoiceUnavailable, match="No transcription model"):
        run(voice.transcribe, b"x", "a.mp3")
    setting(require_cloud_consent=True)
    with pytest.raises(voice.VoiceUnavailable, match="without consent"):
        run(voice.transcribe, b"x", "a.mp3")


def test_speech_and_signed_urls(run, setting, web, consent):
    assert run(voice.synthesize, "hi") is None
    with pytest.raises(voice.VoiceUnavailable):
        run(voice.agent_signed_url)
    setting(elevenlabs_api_key="e", elevenlabs_agent_id="agent")
    web.on("text-to-speech", content=b"mp3")
    assert run(voice.synthesize, "hi") == b"mp3"
    sent = web.sent(-1)["voice_settings"]
    assert sent == {"stability": 0.4, "similarity_boost": 0.75, "style": 0.3, "use_speaker_boost": True, "speed": 1.0}
    setting(elevenlabs_stability=0.9, elevenlabs_speed=1.1)
    assert run(voice.synthesize, "hi") == b"mp3"
    assert web.sent(-1)["voice_settings"]["stability"] == 0.9 and web.sent(-1)["voice_settings"]["speed"] == 1.1
    web.on("text-to-speech", status=401, content=b"no")
    assert run(voice.synthesize, "hi") is None
    web.on("get-signed-url", body={"signed_url": "wss://x"})
    assert run(voice.agent_signed_url) == "wss://x"
    setting(require_cloud_consent=True)
    with pytest.raises(voice.VoiceUnavailable, match="consent"):
        run(voice.signed_url, "agent", "p")


def test_tutor_signed_url_route(client, make_user, setting, web):
    setting(offline_only=True)
    assert client.get("/api/tutor/signed-url").status_code == 503
    setting(offline_only=False)
    owner, outsider = make_user("Owner", "educator"), make_user("Out")
    assert client.get("/api/tutor/signed-url", params={"user_id": owner}).status_code == 503
    setting(elevenlabs_api_key="e", elevenlabs_agent_id="agent")
    web.on("get-signed-url", body={"signed_url": "wss://x"})
    assert ok(client.get("/api/tutor/signed-url"))["signed_url"] == "wss://x"
    assert ok(client.get("/api/tutor/signed-url", params={"user_id": owner}))["signed_url"] == "wss://x"
    code = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "T"}))["code"]
    assert client.get("/api/tutor/signed-url", params={"code": code}).status_code == 400
    assert client.get("/api/tutor/signed-url", params={"code": code, "user_id": outsider}).status_code == 403
    ok(client.get("/api/tutor/signed-url", params={"code": code, "user_id": owner}))
    local = ok(client.post("/api/sessions", json={"owner_id": owner, "topic": "T", "offline": True}))["code"]
    assert client.get("/api/tutor/signed-url", params={"code": local, "user_id": owner}).status_code == 409
    web.on("get-signed-url", status=500, body={})
    assert client.get("/api/tutor/signed-url").status_code == 502
    setting(require_cloud_consent=True)
    assert client.get("/api/tutor/signed-url", params={"user_id": owner}).status_code == 403


def test_audio_storage(client, setting):
    path = storage.save_audio("s1", b"abc", "clip.WAV")
    assert path.endswith(".wav") and storage.resolve(path).read_bytes() == b"abc"
    assert client.get(storage.media_url(path)).content == b"abc"
    assert client.get("/api/media/s1/missing.wav").status_code == 404
    assert storage.save_audio("s1", b"abc", None).endswith(".webm")
    assert storage.save_audio("s1", b"abc", "noext").endswith(".webm")
    with pytest.raises(ValueError, match="Unsupported"):
        storage.save_audio("s1", b"abc", "x.exe")
    with pytest.raises(ValueError, match="too large"):
        storage.save_audio("s1", b"0" * (storage.MAX_BYTES + 1), "x.wav")
    assert storage.resolve("../../etc/passwd") is None
    assert storage.resolve("a\0b") is None
    storage.delete_file(path)
    storage.delete_file(path)
    assert storage.resolve(path) is None and storage.media_url(None) is None
    storage.delete_session_files("s1")
    assert not (storage.settings.storage_dir / "s1").exists()


def test_hub_drops_broken_sockets(run):
    hub = realtime.Hub()
    sent = []

    class Socket:
        def __init__(self, broken):
            self.broken = broken

        async def send_json(self, payload):
            if self.broken:
                raise RuntimeError("closed")
            sent.append(payload)

    good, bad = Socket(False), Socket(True)
    hub.connect("c", good)
    hub.connect("c", bad)
    run(hub.broadcast, "c", "turn", {"n": 1})
    assert sent == [{"event": "turn", "data": {"n": 1}}] and hub.sockets["c"] == {good}
    assert hub.lock("c") is hub.lock("c")
    hub.disconnect("missing", good)


def test_plain_http_helper(monkeypatch):
    class Reply(io.BytesIO):
        status = 200
        headers = {"X": "1"}

    seen = []

    def opened(request, timeout):
        seen.append(request)
        return Reply(b"body")

    monkeypatch.setattr(net.urllib.request, "urlopen", opened)
    assert net.http("https://example.test/a", headers={"A": "b"}) == (200, {"X": "1"}, b"body")
    assert seen[0].get_header("User-agent") == "WhisperChain/5"

    def refused(request, timeout):
        raise net.urllib.error.HTTPError(request.full_url, 418, "no", {}, None)

    monkeypatch.setattr(net.urllib.request, "urlopen", refused)
    with pytest.raises(net.CloudError, match="HTTP 418 from example.test"):
        net.http("https://example.test/a")
    monkeypatch.setattr(net.urllib.request, "urlopen", lambda request, timeout: (_ for _ in ()).throw(OSError()))
    with pytest.raises(net.CloudError, match="request failed: OSError"):
        net.http("https://example.test/a")
