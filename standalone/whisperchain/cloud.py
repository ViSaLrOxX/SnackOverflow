import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class CloudError(Exception):
    pass


def unit(name, default, low=0.0, high=1.0):
    try:
        return min(high, max(low, float(os.environ.get(name, "").strip() or default)))
    except ValueError:
        return default


def settings():
    return {
        "gemini_key": os.environ.get("GEMINI_API_KEY", ""),
        "gemini_model": os.environ.get("WHISPER_GEMINI_MODEL", "gemini-3.1-flash-lite"),
        "gemini_fallback": os.environ.get("WHISPER_GEMINI_FALLBACK_MODEL", "gemini-3-flash-preview"),
        "gemini_version": os.environ.get("GEMINI_API_VERSION", "v1beta"),
        "agent_llm": os.environ.get("ELEVENLABS_AGENT_LLM", "gemini-3.1-flash-lite"),
        "gemini_base": os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com"),
        "el_key": os.environ.get("ELEVENLABS_API_KEY", ""),
        "el_voice": os.environ.get("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM"),
        "el_agent": os.environ.get("ELEVENLABS_AGENT_ID", ""),
        "el_stability": unit("ELEVENLABS_STABILITY", 0.4),
        "el_similarity": unit("ELEVENLABS_SIMILARITY", 0.75),
        "el_style": unit("ELEVENLABS_STYLE", 0.3),
        "el_speed": unit("ELEVENLABS_SPEED", 1.0, 0.7, 1.2),
        "el_model": os.environ.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2"),
        "el_base": os.environ.get("ELEVENLABS_BASE_URL", "https://api.elevenlabs.io"),
        "openrouter_key": os.environ.get("OPENROUTER_API_KEY", ""),
        "openrouter_model": os.environ.get("WHISPER_OPENROUTER_MODEL", "deepseek/deepseek-v4.1-flash"),
        "openrouter_base": os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api"),
        "groq_key": os.environ.get("GROQ_API_KEY", ""),
        "groq_model": os.environ.get("WHISPER_GROQ_MODEL", "openai/gpt-oss-120b"),
        "groq_base": os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai"),
        "cf_token": os.environ.get("CLOUDFLARE_API_TOKEN", ""),
        "cf_account": os.environ.get("CLOUDFLARE_ACCOUNT_ID", ""),
        "cf_model": os.environ.get("WHISPER_CLOUDFLARE_MODEL", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"),
        "cf_base": os.environ.get("CLOUDFLARE_BASE_URL", "https://api.cloudflare.com/client/v4"),
        "mistral_key": os.environ.get("MISTRAL_API_KEY", ""),
        "mistral_model": os.environ.get("WHISPER_MISTRAL_MODEL", "mistral-small-latest"),
        "mistral_base": os.environ.get("MISTRAL_BASE_URL", "https://api.mistral.ai"),
        "cohere_key": os.environ.get("COHERE_API_KEY", ""),
        "cohere_model": os.environ.get("WHISPER_COHERE_EMBED_MODEL", "embed-english-v3.0"),
        "cohere_base": os.environ.get("COHERE_BASE_URL", "https://api.cohere.com"),
        "cohere_threshold": float(os.environ.get("WHISPER_COHERE_THRESHOLD", "0.8")),
        "el_stt_model": os.environ.get("ELEVENLABS_STT_MODEL", "scribe_v1"),
        "llm_preference": os.environ.get("WHISPER_LLM", "gemini"),
        "offline_only": os.environ.get("WHISPER_OFFLINE_ONLY", "") == "1",
    }


def capabilities():
    s = settings()
    online = not s["offline_only"]
    return {
        "gemini": bool(s["gemini_key"]) and online,
        "openrouter": bool(s["openrouter_key"]) and online,
        "openrouter_model": s["openrouter_model"],
        "groq": bool(s["groq_key"]) and online,
        "groq_model": s["groq_model"],
        "cloudflare": bool(s["cf_token"] and s["cf_account"]) and online,
        "cloudflare_model": s["cf_model"],
        "mistral": bool(s["mistral_key"]) and online,
        "mistral_model": s["mistral_model"],
        "cohere": bool(s["cohere_key"]) and online,
        "elevenlabs": bool(s["el_key"]) and online,
        "elevenlabs_agent": bool(s["el_key"]) and online,
        "offline_only": s["offline_only"],
        "gemini_model": s["gemini_model"],
    }


def http(url, data=None, headers=None, method=None, timeout=60):
    merged = {"User-Agent": "WhisperChain/3.3"}
    merged.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=merged, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        raise CloudError("HTTP %d from %s" % (e.code, urllib.parse.urlparse(url).netloc))
    except Exception as e:
        raise CloudError("request failed: %s" % type(e).__name__)


def gemini_generate(parts, json_mode=True):
    s = settings()
    if not s["gemini_key"] or s["offline_only"]:
        raise CloudError("gemini not configured")
    body: dict[str, Any] = {"contents": [{"parts": parts}]}
    if json_mode:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    models = [s["gemini_model"]] + ([s["gemini_fallback"]] if s["gemini_fallback"] else [])

    def post(model):
        url = "%s/%s/models/%s:generateContent?key=%s" % (
            s["gemini_base"].rstrip("/"), s["gemini_version"], urllib.parse.quote(model), urllib.parse.quote(s["gemini_key"]))
        return http(url, json.dumps(body).encode(), {"Content-Type": "application/json"}, "POST")[2]

    def first_available():
        for model in models[:-1]:
            try:
                return post(model)
            except CloudError as e:
                if "HTTP 404" not in str(e):
                    raise
        return post(models[-1])

    raw = first_available()
    try:
        text = json.loads(raw)["candidates"][0]["content"]["parts"][0]["text"]
    except Exception:
        raise CloudError("unreadable gemini response")
    if not isinstance(text, str):
        raise CloudError("unreadable gemini response")
    return text


def gemini_json(prompt):
    text = gemini_generate([{"text": prompt}], True).strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    try:
        return json.loads(text)
    except Exception:
        raise CloudError("gemini did not return json")


def gemini_text(prompt):
    return gemini_generate([{"text": prompt}], False).strip()


def openrouter_generate(prompt, json_mode):
    s = settings()
    if not s["openrouter_key"] or s["offline_only"]:
        raise CloudError("openrouter not configured")
    body = {"model": s["openrouter_model"], "max_tokens": 8000, "messages": [{"role": "user", "content": prompt}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + s["openrouter_key"],
               "X-Title": "Whisper Chain"}
    _, _, raw = http(s["openrouter_base"].rstrip("/") + "/v1/chat/completions", json.dumps(body).encode(), headers, "POST", 90)
    try:
        text = json.loads(raw)["choices"][0]["message"]["content"]
    except Exception:
        raise CloudError("unreadable openrouter response")
    if not isinstance(text, str) or not text.strip():
        raise CloudError("empty openrouter response")
    return text.strip()


def parse_json_text(text):
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    try:
        return json.loads(text)
    except Exception:
        raise CloudError("model did not return json")


def chat_completion(url, key, model, prompt, json_mode, label):
    body = {"model": model, "max_tokens": 4000, "messages": [{"role": "user", "content": prompt}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    _, _, raw = http(url, json.dumps(body).encode(),
                     {"Content-Type": "application/json", "Authorization": "Bearer " + key}, "POST", 90)
    try:
        text = json.loads(raw)["choices"][0]["message"]["content"]
    except Exception:
        raise CloudError("unreadable %s response" % label)
    if not isinstance(text, str) or not text.strip():
        raise CloudError("empty %s response" % label)
    return text.strip()


def groq_generate(prompt, json_mode):
    s = settings()
    if not s["groq_key"] or s["offline_only"]:
        raise CloudError("groq not configured")
    return chat_completion(s["groq_base"].rstrip("/") + "/v1/chat/completions", s["groq_key"], s["groq_model"],
                           prompt, json_mode, "groq")


def mistral_generate(prompt, json_mode):
    s = settings()
    if not s["mistral_key"] or s["offline_only"]:
        raise CloudError("mistral not configured")
    return chat_completion(s["mistral_base"].rstrip("/") + "/v1/chat/completions", s["mistral_key"], s["mistral_model"],
                           prompt, json_mode, "mistral")


def cloudflare_generate(prompt, json_mode):
    s = settings()
    if not (s["cf_token"] and s["cf_account"]) or s["offline_only"]:
        raise CloudError("cloudflare not configured")
    url = "%s/accounts/%s/ai/v1/chat/completions" % (s["cf_base"].rstrip("/"), urllib.parse.quote(s["cf_account"]))
    return chat_completion(url, s["cf_token"], s["cf_model"], prompt, json_mode, "cloudflare")


def llm_json(provider, prompt):
    if provider == "openrouter":
        return parse_json_text(openrouter_generate(prompt, True))
    if provider == "groq":
        return parse_json_text(groq_generate(prompt, True))
    if provider == "cloudflare":
        return parse_json_text(cloudflare_generate(prompt, True))
    if provider == "mistral":
        return parse_json_text(mistral_generate(prompt, True))
    return gemini_json(prompt)


def llm_text(provider, prompt):
    if provider == "openrouter":
        return openrouter_generate(prompt, False)
    if provider == "groq":
        return groq_generate(prompt, False)
    if provider == "cloudflare":
        return cloudflare_generate(prompt, False)
    if provider == "mistral":
        return mistral_generate(prompt, False)
    return gemini_text(prompt)


def cohere_embed(texts, input_type):
    s = settings()
    if not s["cohere_key"] or s["offline_only"]:
        raise CloudError("cohere not configured")
    body = {"model": s["cohere_model"], "texts": list(texts), "input_type": input_type, "embedding_types": ["float"]}
    _, _, raw = http(s["cohere_base"].rstrip("/") + "/v2/embed", json.dumps(body).encode(),
                     {"Content-Type": "application/json", "Authorization": "Bearer " + s["cohere_key"]}, "POST", 60)
    try:
        vecs = json.loads(raw)["embeddings"]["float"]
    except Exception:
        raise CloudError("unreadable cohere response")
    if not isinstance(vecs, list) or len(vecs) != len(texts):
        raise CloudError("cohere returned the wrong number of vectors")
    if not all(isinstance(v, list) and all(isinstance(x, (int, float)) for x in v) for v in vecs):
        raise CloudError("unreadable cohere response")
    return vecs


def eleven_scribe(audio, mime):
    s = settings()
    if not s["el_key"] or s["offline_only"]:
        raise CloudError("elevenlabs not configured")
    boundary = "wc" + os.urandom(8).hex()
    parts = []
    parts.append(("--%s\r\nContent-Disposition: form-data; name=\"model_id\"\r\n\r\n%s\r\n" % (boundary, s["el_stt_model"])).encode())
    parts.append(("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio\"\r\nContent-Type: %s\r\n\r\n"
                  % (boundary, mime or "audio/webm")).encode() + audio + b"\r\n")
    parts.append(("--%s--\r\n" % boundary).encode())
    _, _, raw = http(s["el_base"].rstrip("/") + "/v1/speech-to-text", b"".join(parts),
                     {"Content-Type": "multipart/form-data; boundary=" + boundary, "xi-api-key": s["el_key"]}, "POST", 120)
    try:
        return str(json.loads(raw)["text"]).strip()
    except Exception:
        raise CloudError("unreadable elevenlabs transcription")


def gemini_transcribe(audio, mime):
    parts = [{"text": "Transcribe this spoken explanation exactly. Return only the words spoken."},
             {"inline_data": {"mime_type": mime or "audio/webm", "data": base64.b64encode(audio).decode()}}]
    return gemini_generate(parts, False).strip()


def eleven_tts(text):
    s = settings()
    if not s["el_key"] or s["offline_only"]:
        raise CloudError("elevenlabs not configured")
    url = "%s/v1/text-to-speech/%s" % (s["el_base"].rstrip("/"), urllib.parse.quote(s["el_voice"]))
    settings_body = {"stability": s["el_stability"], "similarity_boost": s["el_similarity"], "style": s["el_style"],
                     "use_speaker_boost": True, "speed": s["el_speed"]}
    body = json.dumps({"text": text, "model_id": s["el_model"], "voice_settings": settings_body}).encode()
    _, _, audio = http(url, body, {"Content-Type": "application/json", "xi-api-key": s["el_key"],
                                    "Accept": "audio/mpeg"}, "POST")
    return audio


def eleven_json(path, body):
    s = settings()
    if not s["el_key"] or s["offline_only"]:
        raise CloudError("elevenlabs not configured")
    _, _, raw = http(s["el_base"].rstrip("/") + path, json.dumps(body).encode(),
                     {"Content-Type": "application/json", "xi-api-key": s["el_key"]}, "POST")
    try:
        return json.loads(raw)
    except Exception:
        raise CloudError("unreadable elevenlabs response")


def eleven_signed_url(agent_id=None):
    s = settings()
    agent_id = agent_id or s["el_agent"]
    if not (s["el_key"] and agent_id) or s["offline_only"]:
        raise CloudError("elevenlabs agent not configured")
    url = "%s/v1/convai/conversation/get-signed-url?agent_id=%s" % (s["el_base"].rstrip("/"), urllib.parse.quote(agent_id))
    _, _, raw = http(url, None, {"xi-api-key": s["el_key"]}, "GET")
    try:
        return json.loads(raw)["signed_url"]
    except Exception:
        raise CloudError("unreadable signed url response")


def live_check_other(provider):
    s = settings()
    if s["offline_only"]:
        return {"ok": False, "provider": provider, "detail": "Offline only mode is on, so no call was made. Unset WHISPER_OFFLINE_ONLY to check the key."}
    have = {"openrouter": s["openrouter_key"], "groq": s["groq_key"], "mistral": s["mistral_key"], "cohere": s["cohere_key"],
            "elevenlabs": s["el_key"], "cloudflare": s["cf_token"] and s["cf_account"]}
    if not have[provider]:
        return {"ok": False, "provider": provider, "detail": missing_key_message(provider)}
    secrets_ = [v for v in (s["openrouter_key"], s["groq_key"], s["mistral_key"], s["cohere_key"], s["el_key"], s["cf_token"]) if v]
    def scrub(text):
        for v in secrets_:
            text = text.replace(v, "[key]")
        return text
    try:
        if provider in ("openrouter", "groq", "mistral", "cloudflare"):
            fn = {"openrouter": openrouter_generate, "groq": groq_generate, "mistral": mistral_generate, "cloudflare": cloudflare_generate}[provider]
            text = fn("Reply with the single word ok.", False)
            model = s[{"openrouter": "openrouter_model", "groq": "groq_model", "mistral": "mistral_model", "cloudflare": "cf_model"}[provider]]
            return {"ok": True, "provider": provider, "model": model, "detail": "%s answered with %r using %s." % (provider.capitalize(), text[:20], model)}
        if provider == "cohere":
            cohere_embed(["ok"], "search_document")
            return {"ok": True, "provider": provider, "detail": "Cohere returned an embedding using %s." % s["cohere_model"]}
        status, _, _ = http(s["el_base"].rstrip("/") + "/v1/user", headers={"xi-api-key": s["el_key"]}, timeout=20)
        try:
            eleven_tts("ok")
        except CloudError as e:
            return {"ok": False, "provider": provider, "detail": "The ElevenLabs key is accepted but speech was refused (%s). The free tier can be switched off for an account that was used through a proxy or VPN. Try again from your own network." % scrub(str(e))}
        return {"ok": True, "provider": provider, "detail": "ElevenLabs accepted the key and returned speech."}
    except CloudError as e:
        return {"ok": False, "provider": provider, "detail": scrub(str(e))}


def live_check(provider="gemini"):
    if provider not in ("gemini", "openrouter", "groq", "mistral", "cohere", "elevenlabs", "cloudflare"):
        return {"ok": False, "provider": provider, "detail": "unknown provider"}
    if provider != "gemini":
        return live_check_other(provider)
    s = settings()
    if s["offline_only"]:
        return {"ok": False, "provider": "gemini", "detail": "Offline only mode is on, so no call was made. Unset WHISPER_OFFLINE_ONLY to check the key."}
    if not s["gemini_key"]:
        return {"ok": False, "provider": "gemini", "detail": missing_key_message("gemini")}
    body = json.dumps({"contents": [{"parts": [{"text": "Reply with the single word ok."}]}]}).encode()
    last = ""
    for model in [s["gemini_model"]] + ([s["gemini_fallback"]] if s["gemini_fallback"] else []):
        url = "%s/%s/models/%s:generateContent?key=%s" % (
            s["gemini_base"].rstrip("/"), s["gemini_version"], urllib.parse.quote(model), urllib.parse.quote(s["gemini_key"]))
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "WhisperChain/4"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read())
            text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            return {"ok": True, "provider": "gemini", "model": model, "detail": "Gemini answered with %r using %s." % (text[:20], model)}
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read())["error"]["message"]
            except Exception:
                msg = ""
            last = ("HTTP %d from Gemini for %s: %s" % (e.code, model, msg)).replace(s["gemini_key"], "[key]").strip()
            if e.code != 404:
                break
        except Exception as e:
            last = "Could not reach Gemini (%s)." % type(e).__name__
            break
    return {"ok": False, "provider": "gemini", "detail": last}


def missing_key_message(provider):
    names = {"gemini": ("Gemini", "GEMINI_API_KEY"), "groq": ("Groq", "GROQ_API_KEY"), "cohere": ("Cohere", "COHERE_API_KEY"),
             "elevenlabs": ("ElevenLabs", "ELEVENLABS_API_KEY"), "mistral": ("Mistral", "MISTRAL_API_KEY"),
             "openrouter": ("OpenRouter", "OPENROUTER_API_KEY"), "cloudflare": ("Cloudflare", "CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID")}
    label, var = names[provider]
    return "No %s key. Add the line %s=your-key to the file named .env next to run.sh (copy .env.example to .env first), then restart." % (label, var)
