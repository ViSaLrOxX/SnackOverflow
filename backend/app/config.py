from __future__ import annotations

import os
import secrets
import socket
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, "").strip() or default


def _unit(name: str, default: float, low: float = 0.0, high: float = 1.0) -> float:
    try:
        return min(high, max(low, float(_env(name, str(default)))))
    except ValueError:
        return default


def _at_least(raw: str, floor: int) -> int:
    return max(floor, int(raw)) if raw.isdigit() else floor


def _db_url(raw: str) -> str:
    for prefix in ("postgres://", "postgresql://"):
        if raw.startswith(prefix):
            raw = "postgresql+asyncpg://" + raw[len(prefix):]
    if not raw.startswith("postgresql+asyncpg://"):
        return raw
    parts = urlsplit(raw)
    query = [("ssl" if k == "sslmode" else k, v) for k, v in parse_qsl(parts.query) if k != "channel_binding"]
    return urlunsplit(parts._replace(query=urlencode(query)))


def split_ssl(url: str) -> tuple[str, dict]:
    if not url.startswith("postgresql+asyncpg://"):
        return url, {}
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    mode = query.pop("sslmode", None)
    query.pop("channel_binding", None)
    clean = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    if mode in (None, "disable", "allow", "prefer"):
        return clean, {}
    return clean, {"ssl": True}


def reachable(url: str, timeout: float = 4.0) -> bool:
    if not url.startswith("postgresql"):
        return True
    parts = urlsplit(url)
    try:
        with socket.create_connection((parts.hostname, parts.port or 5432), timeout=timeout):
            return True
    except OSError:
        return False


def _sqlite_url() -> str:
    return f"sqlite+aiosqlite:///{_env('SQLITE_PATH', str(BACKEND_DIR / 'whisper.db'))}"


@dataclass(frozen=True)
class Settings:
    database_url: str = _db_url(_env("DATABASE_URL", _sqlite_url()))
    tiger_url: str = "" if _env("DATABASE_URL") else _db_url(_env("TIGER_DATABASE_URL"))
    storage_dir: Path = Path(_env("STORAGE_DIR", str(BACKEND_DIR / "storage")))

    analysis_provider: str = _env("ANALYSIS_PROVIDER", "gemini")
    interview_provider: str = _env("INTERVIEW_PROVIDER", "openai")
    gemini_api_key: str = _env("GEMINI_API_KEY")
    gemini_model: str = _env("GEMINI_MODEL", "gemini-3.1-flash-lite")
    gemini_fallback_model: str = _env("GEMINI_FALLBACK_MODEL", "gemini-3-flash-preview")
    openai_api_key: str = _env("OPENAI_API_KEY")
    openai_model: str = _env("OPENAI_MODEL", "gpt-5-mini")
    anthropic_api_key: str = _env("ANTHROPIC_API_KEY")
    anthropic_model: str = _env("ANTHROPIC_MODEL", "claude-opus-5-5")
    groq_api_key: str = _env("GROQ_API_KEY")
    groq_model: str = _env("GROQ_MODEL", "openai/gpt-oss-120b")
    groq_base_url: str = _env("GROQ_BASE_URL", "https://api.groq.com/openai")
    mistral_api_key: str = _env("MISTRAL_API_KEY")
    mistral_model: str = _env("MISTRAL_MODEL", "mistral-small-latest")
    mistral_base_url: str = _env("MISTRAL_BASE_URL", "https://api.mistral.ai")
    openrouter_api_key: str = _env("OPENROUTER_API_KEY")
    openrouter_model: str = _env("OPENROUTER_MODEL", "deepseek/deepseek-v4.1-flash")
    openrouter_base_url: str = _env("OPENROUTER_BASE_URL", "https://openrouter.ai/api")
    cloudflare_api_token: str = _env("CLOUDFLARE_API_TOKEN")
    cloudflare_account_id: str = _env("CLOUDFLARE_ACCOUNT_ID")
    cloudflare_model: str = _env("CLOUDFLARE_MODEL", "@cf/meta/llama-3.3-70b-instruct-fp8-fast")
    cloudflare_base_url: str = _env("CLOUDFLARE_BASE_URL", "https://api.cloudflare.com/client/v4")

    cohere_api_key: str = _env("COHERE_API_KEY")
    cohere_model: str = _env("COHERE_EMBED_MODEL", "embed-english-v3.0")
    cohere_base_url: str = _env("COHERE_BASE_URL", "https://api.cohere.com")
    cohere_threshold: float = float(_env("COHERE_THRESHOLD", "0.8"))

    offline_only: bool = (_env("WHISPER_OFFLINE_ONLY", "") or _env("OFFLINE_ONLY", "")).lower() in ("1", "true", "yes")
    elevenlabs_facilitator_agent_id: str = _env("ELEVENLABS_FACILITATOR_AGENT_ID")
    elevenlabs_agent_llm: str = _env("ELEVENLABS_AGENT_LLM", "gemini-3.1-flash-lite")
    elevenlabs_socratic_agent_id: str = _env("ELEVENLABS_SOCRATIC_AGENT_ID")
    auth0_client_id: str = _env("AUTH0_CLIENT_ID")
    auth0_client_secret: str = _env("AUTH0_CLIENT_SECRET")
    auth0_allowed_emails: frozenset[str] = frozenset(v.lower() for v in _csv(_env("AUTH0_ALLOWED_EMAILS")))
    auth0_lecturer_emails: frozenset[str] = frozenset(v.lower() for v in _csv(_env("AUTH0_LECTURER_EMAILS")))
    session_secret: str = _env("WHISPER_SESSION_SECRET") or secrets.token_hex(32)
    base_url: str = _env("WHISPER_BASE_URL", "http://localhost:5173").rstrip("/")
    require_cloud_consent: bool = _env("REQUIRE_CLOUD_CONSENT", "").lower() in ("1", "true", "yes")
    insights_min_students: int = _at_least(_env("INSIGHTS_MIN_STUDENTS"), 3)
    stripe_secret_key: str = _env("STRIPE_SECRET_KEY")
    stripe_price_id: str = _env("STRIPE_PRICE_ID")
    stripe_webhook_secret: str = _env("STRIPE_WEBHOOK_SECRET")

    elevenlabs_api_key: str = _env("ELEVENLABS_API_KEY")
    elevenlabs_agent_id: str = _env("ELEVENLABS_AGENT_ID")
    elevenlabs_stt_model: str = _env("ELEVENLABS_STT_MODEL", "scribe_v1")
    elevenlabs_tts_model: str = _env("ELEVENLABS_TTS_MODEL", "eleven_multilingual_v2")
    elevenlabs_voice_id: str = _env("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
    elevenlabs_stability: float = _unit("ELEVENLABS_STABILITY", 0.4)
    elevenlabs_similarity: float = _unit("ELEVENLABS_SIMILARITY", 0.75)
    elevenlabs_style: float = _unit("ELEVENLABS_STYLE", 0.3)
    elevenlabs_speed: float = _unit("ELEVENLABS_SPEED", 1.0, 0.7, 1.2)

    auth0_domain: str = _env("AUTH0_DOMAIN").removeprefix("https://").rstrip("/")
    auth0_audience: str = _env("AUTH0_AUDIENCE")

    youtube_api_key: str = _env("YOUTUBE_API_KEY")

    retained_threshold: float = float(_env("RETAINED_THRESHOLD", "0.5"))

    cors_origins: list[str] = field(
        default_factory=lambda: _csv(_env("CORS_ORIGINS", "http://localhost:5173"))
    )

    def provider_key(self, provider: str) -> str:
        if self.offline_only:
            return ""
        cloudflare = self.cloudflare_api_token if self.cloudflare_account_id else ""
        return {"gemini": self.gemini_api_key, "openai": self.openai_api_key,
                "anthropic": self.anthropic_api_key, "groq": self.groq_api_key,
                "mistral": self.mistral_api_key, "openrouter": self.openrouter_api_key,
                "cloudflare": cloudflare}.get(provider, "")

    @property
    def server_sign_in(self) -> bool:
        return bool(self.auth0_domain and self.auth0_client_id and self.auth0_client_secret)

    @property
    def auth_enabled(self) -> bool:
        return bool(self.auth0_domain and self.auth0_audience) or self.server_sign_in

    @property
    def auth_problem(self) -> str:
        """Why the Auth0 settings cannot be used: some are set, but not enough to turn sign-in on."""
        given = (self.auth0_domain, self.auth0_audience, self.auth0_client_id, self.auth0_client_secret,
                 self.auth0_allowed_emails, self.auth0_lecturer_emails)
        if self.auth_enabled or not any(given):
            return ""
        return ("Sign-in is only partly set up, so it would be off. Set AUTH0_DOMAIN with AUTH0_AUDIENCE, or with "
                "AUTH0_CLIENT_ID and AUTH0_CLIENT_SECRET, or leave every AUTH0_ setting empty.")

    @property
    def elevenlabs_enabled(self) -> bool:
        return bool(self.elevenlabs_api_key) and not self.offline_only

    @property
    def stt_enabled(self) -> bool:
        return self.elevenlabs_enabled or bool(self.provider_key("gemini"))

    @property
    def tts_enabled(self) -> bool:
        return self.elevenlabs_enabled and bool(self.elevenlabs_voice_id)

    @property
    def voice_agent_enabled(self) -> bool:
        return self.elevenlabs_enabled and bool(self.elevenlabs_agent_id)

    @property
    def paraphrase_enabled(self) -> bool:
        return bool(self.cohere_api_key) and not self.offline_only


settings = Settings()
