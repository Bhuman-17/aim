"""
config.py — Reads every environment variable into one typed Settings object.

Called by: almost everything (via `get_settings()`)
Calls:     pydantic-settings, which reads the ONE master `.env` at the project root
Tested in: tests/unit/core/test_env_parsing.py (list parsing), tests/unit/core/test_production_config.py
           (production checks, .env.example lists every setting)

Rules:
  * No other file calls os.getenv(). Need a setting? Add it here with a type and a default,
    and add its NAME (never its value) to the root `.env.example`.
  * There is one `.env` for the whole project (backend + frontend). The backend reads every
    name without the VITE_ prefix; Vite reads only VITE_* names (see frontend/vite.config.ts).
  * Empty values in `.env` count as "not set", so the default below is used.
  * Lists (ALGORITHMS, ADMIN_ROLES) may be written as JSON (["a","b"]) or comma-separated (a,b).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.env_parsing import parse_list

# backend/app/core/config.py -> parents[3] is the project root, where the master .env lives.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
ROOT_ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_ENV_FILE,  # a missing file is fine (e.g. on Render, values come from the dashboard)
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # "NAME=" with no value -> use the default
        extra="ignore",  # VITE_*, E2E_* and FinDoc leftovers are ignored
    )

    # ===== App =====
    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    frontend_url: str = "http://localhost:5173"
    bootstrap_demo_data: bool = False

    # ===== Sign-in =====
    auth_mode: Literal["local", "auth0"] = "local"
    local_user_name: str = "Local Developer"
    local_user_email: str = "dev@aim.local"
    # Who the local login is. Change it (for one process) to try AIm as a fresh user without touching yours.
    local_user_sub: str = "local|developer"
    local_user_role: str = "admin"
    auth0_domain: str = ""
    api_audience: str = ""
    algorithms_raw: str = Field(default="RS256", validation_alias=AliasChoices("ALGORITHMS", "algorithms"))
    auth0_role_namespace: str = ""
    admin_roles_raw: str = Field(
        default="admin-aim", validation_alias=AliasChoices("ADMIN_ROLES", "admin_roles")
    )
    reviewer_roles_raw: str = Field(
        default="reviewer-aim", validation_alias=AliasChoices("REVIEWER_ROLES", "reviewer_roles")
    )
    # Local mode only: the roles the fake local login has, e.g. "admin-aim,reviewer-aim" (default: none).
    local_user_roles_raw: str = Field(
        default="", validation_alias=AliasChoices("LOCAL_USER_ROLES", "local_user_roles")
    )

    # ===== Database (app connects as a NON-owner role so row-level security always applies) =====
    db_url: str = "postgresql+psycopg://pilot_app:pilot_app@localhost:5432/pilot"
    db_migration_url: str = "postgresql+psycopg://pilot_owner:pilot_owner@localhost:5432/pilot"
    # Connect over IPv4 only (db/connect_retry.ipv4_hostaddr): for a network whose IPv6 is broken, where
    # every connection otherwise waits for the IPv6 addresses to time out first.
    db_force_ipv4: bool = False
    # Every outbound HTTPS call over IPv4 (core/network.py), for local networks with broken IPv6.
    net_force_ipv4: bool = False
    embed_dim: int = 1536

    # ===== AI models (SMART: Safety review, Clarifier, Curriculum, Critic · FAST: Router, chat) =====
    llm_provider: Literal["openai"] = "openai"
    openai_api_key: str = ""
    # gpt-5-mini / gpt-5-nano were retired by OpenAI (404 "deprecated", seen 12 Dec 2026).
    llm_model_smart: str = "gpt-5.4-mini"
    llm_model_fast: str = "gpt-5.4-mini"
    # The Critic (it runs while the plan is already on screen): empty = the SMART model. The cheapest
    # model that keeps plan_quality >= 80% in evaluation/run_evals.py: gpt-5-nano (93.1%, 11 Dec 2026).
    llm_model_critic: str = "gpt-5.4-nano"
    llm_critic_effort: str = "none"  # "minimal" still works: agents/llm.effort_for translates it
    embedding_model: str = "text-embedding-3-small"
    chat_reasoning_effort: str = "low"
    chat_agent_planner_effort: str = "medium"
    provider_requests_per_minute: int = 60
    # "Explore a demo" (core/demo.py): a read-only demo account, no sign-up. Off unless DEMO_ENABLED=true;
    # DEMO_TOKEN_SECRET (32+ characters) signs the short-lived demo tokens.
    demo_enabled: bool = False
    demo_token_secret: str = ""
    demo_token_minutes: int = Field(default=120, ge=5, le=720)
    # Abuse protection (core/abuse_guard.py): requests per minute per IP, and the largest request body.
    rate_limit_per_minute: int = Field(default=300, ge=1)
    rate_limit_public_per_minute: int = Field(default=60, ge=1)
    rate_limit_account_per_minute: int = Field(default=20, ge=1)
    max_body_bytes: int = Field(default=1_000_000, ge=1024)
    # X-Forwarded-For entries added by our own proxies (Render adds 1); 0 = use the socket address.
    trusted_proxy_hops: int = Field(default=1, ge=0)
    # Cost guard (core/usage_limit.py): paid model calls per day; 0 = off (refused in production).
    ai_calls_per_user_per_day: int = Field(default=150, ge=0)
    ai_calls_per_day: int = Field(default=1500, ge=0)

    # ===== Web search (Tavily first, Exa as fallback; through MCP when enabled) =====
    mcp_enabled: bool = True
    tavily_enabled: bool = True
    tavily_api_key: str = ""
    tavily_mcp_url: str = "https://mcp.tavily.com/mcp/"
    exa_enabled: bool = True
    exa_api_key: str = ""
    exa_mcp_url: str = "https://mcp.exa.ai/mcp"
    open_web_searches_per_minute: int = 10

    # ===== Teams (hidden in v2; code and data are kept) =====
    # False: every /teams endpoint answers 404 (after sign-in is checked) and the app shows no Teams.
    teams_enabled: bool = False

    # ===== Voice ("Talk to AIm"; the button is hidden unless this is true) =====
    # ElevenLabs Scribe hears (single-use tokens minted by this backend only) and TTS speaks; AIm's
    # own chat stays the brain. The API key never reaches the browser.
    elevenlabs_enabled: bool = False
    elevenlabs_api_key: str = ""
    elevenlabs_agent_id: str = ""  # optional: only for a signed agent URL (not used by the app yet)
    elevenlabs_voice_id: str = ""  # without it AIm listens but does not speak
    elevenlabs_stt_model: str = "scribe_v2_realtime"
    elevenlabs_tts_model: str = "eleven_flash_v2_5"
    elevenlabs_tts_output_format: str = "mp3_44100_64"
    elevenlabs_auto_speak: bool = False  # speak every reply while voice is on (else only on tap)
    voice_chars_per_user_per_day: int = Field(default=2000, ge=0)  # spoken characters; 0 = off
    voice_chars_per_day: int = Field(default=20000, ge=0)  # everyone together

    # ===== Plan images (Unsplash; without a key, a built-in illustration per goal type) =====
    unsplash_access_key: str = ""
    unsplash_requests_per_hour: int = Field(
        default=40, ge=0
    )  # the demo key allows 50; cached answers are free

    # ===== Trip extras (map, weather, exchange rate; free services, no key) =====
    # OpenStreetMap Nominatim (1 request a second), Open-Meteo, Frankfurter; cached (integrations/places.py).
    trip_extras_enabled: bool = True

    # ===== RAG =====
    retrieval_candidate_k: int = 24
    retrieval_answer_top_k: int = 6
    retrieval_llm_rerank: bool = False
    retrieval_max_context_chars: int = 12000

    # ===== Tracing and errors =====
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"
    sentry_dsn: str = ""

    # ===== Email =====
    # smtp (default) or an HTTPS email API: resend | postmark | brevo (for hosts that block SMTP ports,
    # like Render's free plan). Nothing configured = invites show a copy-link instead.
    email_provider: Literal["smtp", "resend", "postmark", "brevo"] = "smtp"
    email_api_key: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    application_email: str = ""
    support_email: str = ""

    # ===== Reminders (jobs/reminders.py) =====
    # An in-process job (APScheduler) every few minutes: "15 min before", "deadline in 3 days",
    # "goal at risk" and the opt-in daily briefing email. Safe on several instances (unique keys).
    reminder_engine_enabled: bool = True
    reminder_interval_minutes: int = Field(default=5, ge=1, le=60)

    # ===== Redis (optional; Upstash-compatible rediss://) =====
    # Shares the daily AI limits and per-minute limits across restarts and servers, and caches web
    # searches for 24 h. Empty REDIS_URL (or REDIS_ENABLED=false) = in-memory, exactly as before.
    redis_enabled: bool = True
    redis_url: str = ""
    redis_key_prefix: str = "aim:"

    # ===== File storage (optional; Cloudflare R2, S3-compatible) =====
    # Keeps each uploaded PDF privately so citations can open it. All four empty (or
    # R2_ENABLED=false) = files are not kept, exactly as before.
    r2_enabled: bool = True
    r2_endpoint_url: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = ""

    default_timezone: str = "Asia/Kolkata"

    # ALGORITHMS / ADMIN_ROLES are read as raw text (see the aliases above) and parsed here,
    # so both JSON (["RS256"]) and comma-separated (RS256) values from FinDoc's .env work.
    @property
    def algorithms(self) -> list[str]:
        return parse_list(self.algorithms_raw) or ["RS256"]

    @property
    def admin_roles(self) -> list[str]:
        return parse_list(self.admin_roles_raw)

    @property
    def reviewer_roles(self) -> list[str]:
        return parse_list(self.reviewer_roles_raw)

    @property
    def local_user_roles(self) -> list[str]:
        return parse_list(self.local_user_roles_raw)

    @property
    def local_auth_allowed(self) -> bool:
        """The fake local login works only on a developer machine, never in production."""
        return self.auth_mode == "local" and self.app_env != "production"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def production_problems(self) -> list[str]:
        """What makes these settings unsafe to serve real users. Names only, never values.
        main.create_app refuses to start in production while this list is not empty."""
        if not self.is_production:
            return []
        problems: list[str] = []
        if self.demo_enabled and len(self.demo_token_secret) < 32:
            problems.append("DEMO_TOKEN_SECRET must be at least 32 characters when DEMO_ENABLED=true")
        if self.auth_mode != "auth0":
            problems.append("AUTH_MODE must be auth0 (the local sign-in is for development only)")
        if not self.auth0_domain or not self.api_audience:
            problems.append("AUTH0_DOMAIN and API_AUDIENCE must be set")
        front = urlsplit(self.frontend_url)
        if (
            front.scheme != "https"
            or front.hostname in {None, "localhost", "127.0.0.1"}
            or "*" in self.frontend_url
        ):
            problems.append(
                "FRONTEND_URL must be the real https:// address of the web app (it is the only CORS origin)"
            )
        app_db, owner_db = urlsplit(self.db_url), urlsplit(self.db_migration_url)
        if app_db.hostname in {None, "localhost", "127.0.0.1"}:
            problems.append("DB_URL must point at the production database")
        if app_db.username and app_db.username == owner_db.username:
            problems.append(
                "DB_URL must use the app role (pilot_app), not the owner role from DB_MIGRATION_URL"
            )
        if not self.openai_api_key:
            problems.append("OPENAI_API_KEY must be set")
        if self.log_level.upper() == "DEBUG":
            problems.append("LOG_LEVEL must not be DEBUG (debug logs may contain personal data)")
        if not self.ai_calls_per_user_per_day or not self.ai_calls_per_day:
            problems.append(
                "AI_CALLS_PER_USER_PER_DAY and AI_CALLS_PER_DAY must be above 0 (the cost guard must be on)"
            )
        if self.elevenlabs_enabled and (
            not self.voice_chars_per_user_per_day or not self.voice_chars_per_day
        ):
            problems.append(
                "VOICE_CHARS_PER_USER_PER_DAY and VOICE_CHARS_PER_DAY must be above 0 with voice on"
            )
        if self.elevenlabs_enabled and not self.elevenlabs_api_key:
            problems.append("ELEVENLABS_API_KEY must be set when ELEVENLABS_ENABLED is true")
        if self.bootstrap_demo_data:
            problems.append("BOOTSTRAP_DEMO_DATA must be false")
        if self.redis_ready and not self.redis_url.startswith("rediss://"):
            problems.append("REDIS_URL must start with rediss:// (TLS) in production")
        if self.r2_partly_set:
            problems.append(
                "R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and R2_BUCKET_NAME"
                " must be all set or all empty"
            )
        return problems

    @property
    def redis_ready(self) -> bool:
        return self.redis_enabled and bool(self.redis_url)

    @property
    def _r2_values(self) -> list[str]:
        return [self.r2_endpoint_url, self.r2_access_key_id, self.r2_secret_access_key, self.r2_bucket_name]

    @property
    def r2_ready(self) -> bool:
        return self.r2_enabled and all(self._r2_values)

    @property
    def r2_partly_set(self) -> bool:
        return self.r2_enabled and any(self._r2_values) and not all(self._r2_values)

    @property
    def web_search_ready(self) -> bool:
        return (self.tavily_enabled and bool(self.tavily_api_key)) or (
            self.exa_enabled and bool(self.exa_api_key)
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
