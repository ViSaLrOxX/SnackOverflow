from __future__ import annotations

import json
import logging
from typing import Any, Literal, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .. import datalog
from ..config import settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
Task = Literal["analysis", "interview"]
ORDER = ["gemini", "openai", "anthropic", "groq", "mistral", "openrouter", "cloudflare"]

_clients: dict[str, Any] = {}


def available_providers() -> list[str]:
    return [p for p in ORDER if settings.provider_key(p)]


def _candidates(task: Task) -> list[str]:
    preferred = settings.analysis_provider if task == "analysis" else settings.interview_provider
    return [p for p in dict.fromkeys([preferred, *ORDER]) if settings.provider_key(p)]


def model_available(task: Task) -> bool:
    """Whether any provider is both configured and allowed to receive a request right now."""
    return datalog.cloud_allowed() and any(datalog.cloud_allowed(p) for p in _candidates(task))


async def structured(task: Task, system: str, prompt: str, schema: type[T]) -> tuple[T | None, str | None]:
    if not datalog.cloud_allowed():
        return None, None
    for provider in _candidates(task):
        if not datalog.cloud_allowed(provider):
            continue
        try:
            await datalog.record(provider, f"{task}: {schema.__name__}", len((system + prompt).encode()))
            text = await _CALLS[provider](system, prompt, schema)
        except Exception as e:
            log.warning("%s call failed (%s): %s", provider, type(e).__name__, e)
            continue
        if text is None:
            continue
        try:
            return schema.model_validate_json(text), provider
        except ValidationError as e:
            log.warning("%s returned invalid %s: %s", provider, schema.__name__, e)
    return None, None


async def _gemini(system: str, prompt: str, schema: type[BaseModel]) -> str | None:
    from google import genai
    from google.genai import types

    client = _clients.get("gemini")
    if client is None:
        client = _clients["gemini"] = genai.Client(api_key=settings.gemini_api_key)
    models = [m for m in dict.fromkeys([settings.gemini_model, settings.gemini_fallback_model]) if m]
    for i, model in enumerate(models):
        try:
            response = await client.aio.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_json_schema=schema.model_json_schema(),
                ),
            )
        except Exception as e:
            if i == len(models) - 1 or getattr(e, "code", None) != 404:
                raise
            continue
        return response.text
    return None


async def _openai(system: str, prompt: str, schema: type[BaseModel]) -> str | None:
    import openai

    client = _clients.get("openai")
    if client is None:
        client = _clients["openai"] = openai.AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.responses.parse(
        model=settings.openai_model,
        instructions=system,
        input=prompt,
        text_format=schema,
    )
    parsed = response.output_parsed
    return parsed.model_dump_json() if parsed is not None else None


async def _anthropic(system: str, prompt: str, schema: type[BaseModel]) -> str | None:
    import anthropic

    client = _clients.get("anthropic")
    if client is None:
        client = _clients["anthropic"] = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    response = await client.beta.messages.create(
        model=settings.anthropic_model,
        max_tokens=4000,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema.model_json_schema()}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        return None
    return "".join(b.text for b in response.content if b.type == "text")  # type: ignore[union-attr]


def _compatible_endpoint(provider: str) -> tuple[str, str, str]:
    if provider == "groq":
        return f"{settings.groq_base_url}/v1/chat/completions", settings.groq_api_key, settings.groq_model
    if provider == "mistral":
        return f"{settings.mistral_base_url}/v1/chat/completions", settings.mistral_api_key, settings.mistral_model
    if provider == "openrouter":
        return (f"{settings.openrouter_base_url}/v1/chat/completions", settings.openrouter_api_key,
                settings.openrouter_model)
    return (f"{settings.cloudflare_base_url}/accounts/{settings.cloudflare_account_id}/ai/v1/chat/completions",
            settings.cloudflare_api_token, settings.cloudflare_model)


def _unfence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:]
    return text.strip()


def _compatible(provider: str):
    async def call(system: str, prompt: str, schema: type[BaseModel]) -> str | None:
        url, key, model = _compatible_endpoint(provider)
        system = (f"{system}\n\nReturn only a JSON object matching this JSON schema:\n"
                  f"{json.dumps(schema.model_json_schema())}")
        async with httpx.AsyncClient(timeout=90) as client:
            r = await client.post(url, headers={"Authorization": f"Bearer {key}"}, json={
                "model": model, "max_tokens": 4000, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"]
        return _unfence(text) if isinstance(text, str) and text.strip() else None

    return call


async def embed(texts: list[str]) -> list[list[float]] | None:
    if not (settings.paraphrase_enabled and datalog.cloud_allowed("cohere")):
        return None
    try:
        await datalog.record("cohere", "paraphrase check: embeddings", sum(len(t.encode()) for t in texts))
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(f"{settings.cohere_base_url}/v2/embed",
                                  headers={"Authorization": f"Bearer {settings.cohere_api_key}"},
                                  json={"model": settings.cohere_model, "texts": texts,
                                        "input_type": "search_document", "embedding_types": ["float"]})
            r.raise_for_status()
            vectors = r.json()["embeddings"]["float"]
    except (httpx.HTTPError, KeyError, TypeError, ValueError, datalog.DataLogUnavailable) as e:
        log.warning("Cohere embeddings failed (%s)", type(e).__name__)
        return None
    return vectors if len(vectors) == len(texts) else None


_CALLS = {"gemini": _gemini, "openai": _openai, "anthropic": _anthropic,
          **{p: _compatible(p) for p in ("groq", "mistral", "openrouter", "cloudflare")}}
