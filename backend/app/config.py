"""
Application configuration loaded from environment variables via pydantic-settings.

All model names, API keys, DB credentials, and budget thresholds come from `.env`.
Secrets (`google_api_key`, `tavily_api_key`, `postgres_password`, `neo4j_password`)
intentionally default to `""` so that no credential is ever hardcoded in source;
`scripts/check_env.py` validates that required values are populated before running.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote_plus

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_DEFAULT_ENV_FILES = (_BACKEND_DIR / ".env", Path(".env"))


class Settings(BaseSettings):
    """Central configuration for the Mowsis Deep Research Agent backend."""

    model_config = SettingsConfigDict(
        env_file=_DEFAULT_ENV_FILES,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── LLM / Embedding (Google Gemini + Anthropic Claude + OpenAI) ──
    llm_provider: str = "gemini"  # "gemini" | "claude" | "openai"
    google_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    claude_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("CLAUDE_API_KEY", "ANTHROPIC_API_KEY"),
    )
    claude_model: str = "claude-haiku-5-5"
    claude_judge_model: str = "claude-sonnet-5-5"
    # OpenAI (optional third provider; any OpenAI-compatible endpoint via OPENAI_BASE_URL)
    openai_api_key: str = ""
    openai_base_url: str = ""
    openai_model: str = "gpt-5-mini"
    # Only sent to reasoning models (gpt-5*, o*): "minimal" | "low" | "medium" | "high"
    openai_reasoning_effort: str = "low"
    embedding_provider: str = "gemini"  # "gemini" | "openai"
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768

    # ── Search APIs ──
    tavily_api_key: str = ""
    semantic_scholar_api_key: str = ""

    # ── PostgreSQL ──
    postgres_user: str = "mowsis"
    postgres_password: str = ""
    postgres_db: str = "mowsis"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_url_override: str = ""

    # ── Qdrant (Vector DB) ──
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "research_knowledge_base"

    # ── Neo4j (Graph DB, pluggable via enable_neo4j; supports local Docker & Neo4j Aura) ──
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = Field(
        default="neo4j",
        validation_alias=AliasChoices("NEO4J_USER", "NEO4J_USERNAME"),
    )
    neo4j_password: str = ""
    neo4j_database: str = "neo4j"
    enable_neo4j: bool = True

    # ── Hard Session Budget (spec 00 & 02) ──
    session_token_budget: int = 150_000
    max_loops: int = 3
    max_rewrites: int = 2
    session_timeout_seconds: int = 300

    # ── Soft Per-Session Call Caps (Q6 decision) ──
    max_tavily_calls: int = 4
    max_scholar_calls: int = 6
    max_documents_to_read: int = 8
    pdf_max_chunks: int = 12

    # ── HITL & Guardrail Toggles (spec 00) ──
    enable_hitl_source_curation: bool = True
    enable_hitl_report_review: bool = True
    enable_live_citation_link_check: bool = True
    strict_it_domain: bool = True

    # ── App & Security Settings ──
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://localhost:3000"
    api_rate_limit_per_minute: int = 60

    @property
    def postgres_dsn(self) -> str:
        """ Libpq / psycopg connection URI built from `POSTGRES_*` (or override)."""
        if self.postgres_url_override:
            return self.postgres_url_override
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        auth = f"{user}:{password}" if self.postgres_password else user
        return f"postgresql://{auth}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def postgres_url(self) -> str:
        """Backward-compatible alias for `postgres_dsn`."""
        return self.postgres_dsn

    @property
    def max_total_input_tokens(self) -> int:
        """Backward-compatible alias for `session_token_budget` (removed in W3-6)."""
        return self.session_token_budget

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() == "development"


# Singleton instance — import this throughout the app
settings = Settings()
