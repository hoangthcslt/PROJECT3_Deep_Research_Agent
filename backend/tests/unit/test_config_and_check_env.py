"""Unit tests for `app.config.Settings` and `scripts.check_env` (W3-0)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import respx

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts import check_env  # noqa: E402

from app.config import Settings  # noqa: E402


def _make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "_env_file": None,
        "google_api_key": "test-google-key",
        "gemini_model": "gemini-2.5-flash",
        "embedding_model": "gemini-embedding-001",
        "embedding_dim": 768,
        "tavily_api_key": "test-tavily-key",
        "semantic_scholar_api_key": "test-s2-key",
        "postgres_user": "mowsis",
        "postgres_password": "secret-pg-password",
        "postgres_db": "mowsis",
        "postgres_host": "localhost",
        "postgres_port": 5432,
        "neo4j_user": "neo4j",
        "neo4j_password": "secret-neo4j-password",
        "enable_neo4j": True,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_settings_defaults_have_no_hardcoded_passwords() -> None:
    cfg = Settings(_env_file=None)
    assert cfg.embedding_model == "gemini-embedding-001"
    assert cfg.embedding_dim == 768
    assert cfg.session_token_budget == 150_000
    assert cfg.max_loops == 3
    assert cfg.max_rewrites == 2
    assert cfg.session_timeout_seconds == 300
    assert cfg.enable_neo4j is True
    assert cfg.google_api_key == ""
    assert cfg.tavily_api_key == ""
    assert cfg.postgres_password == ""
    assert cfg.neo4j_password == ""


def test_postgres_dsn_built_from_components_and_url_encoded() -> None:
    cfg = _make_settings(postgres_password="p@ss:w/rd")
    assert cfg.postgres_dsn == "postgresql://mowsis:p%40ss%3Aw%2Frd@localhost:5432/mowsis"
    assert cfg.postgres_url == cfg.postgres_dsn


def test_neo4j_aura_env_aliases_are_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEO4J_USERNAME", "88630b5a")
    monkeypatch.setenv("NEO4J_DATABASE", "88630b5a")
    cfg = Settings(_env_file=None)
    assert cfg.neo4j_user == "88630b5a"
    assert cfg.neo4j_database == "88630b5a"


def test_check_required_env_reports_missing_secrets() -> None:
    cfg = Settings(_env_file=None)
    res = check_env.check_required_env(cfg)
    assert res.status == "FAIL"
    for key in ("GOOGLE_API_KEY", "TAVILY_API_KEY", "POSTGRES_PASSWORD", "NEO4J_PASSWORD"):
        assert key in res.detail


def test_check_required_env_allows_empty_neo4j_password_when_disabled() -> None:
    cfg = _make_settings(enable_neo4j=False, neo4j_password="")
    res = check_env.check_required_env(cfg)
    assert res.status == "OK"


def test_check_required_env_rejects_wrong_embedding_dim() -> None:
    cfg = _make_settings(embedding_dim=1536)
    res = check_env.check_required_env(cfg)
    assert res.status == "FAIL"
    assert "768" in res.detail


async def test_check_gemini_embedding_verifies_768_dimensions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from google import genai

    class _FakeModels:
        def embed_content(self, *, model: str, contents: Any, config: Any) -> Any:
            assert model == "gemini-embedding-001"
            assert config.output_dimensionality == 768
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1] * 768)])

    monkeypatch.setattr(genai, "Client", lambda api_key: SimpleNamespace(models=_FakeModels()))

    res = await check_env.check_gemini_embedding(_make_settings())
    assert res.status == "OK"
    assert "768 dims" in res.detail


async def test_check_gemini_embedding_fails_on_wrong_dimension(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from google import genai

    class _FakeModels:
        def embed_content(self, **_: Any) -> Any:
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1] * 512)])

    monkeypatch.setattr(genai, "Client", lambda api_key: SimpleNamespace(models=_FakeModels()))

    res = await check_env.check_gemini_embedding(_make_settings())
    assert res.status == "FAIL"
    assert "512" in res.detail


@respx.mock
async def test_check_semantic_scholar_ok_with_api_key() -> None:
    route = respx.get("https://api.semanticscholar.org/graph/v1/paper/search").mock(
        return_value=httpx.Response(200, json={"data": [{"title": "Attention", "year": 2017}]})
    )
    res = await check_env.check_semantic_scholar(_make_settings())
    assert route.called
    assert route.calls.last.request.headers.get("x-api-key") == "test-s2-key"
    assert res.status == "OK"


@respx.mock
async def test_check_semantic_scholar_429_without_key_is_warn() -> None:
    respx.get("https://api.semanticscholar.org/graph/v1/paper/search").mock(
        return_value=httpx.Response(429, text="rate limited")
    )
    res = await check_env.check_semantic_scholar(_make_settings(semantic_scholar_api_key=""))
    assert res.status == "WARN"
    assert res.passed is True


async def test_check_neo4j_skips_when_disabled() -> None:
    res = await check_env.check_neo4j(_make_settings(enable_neo4j=False, neo4j_password=""))
    assert res.status == "SKIP"
    assert res.passed is True


async def test_run_all_checks_and_format_table() -> None:
    async def _ok_check(_: Settings) -> check_env.CheckResult:
        return check_env.CheckResult("dummy_service", "OK", "healthy")

    results = await check_env.run_all_checks(_make_settings(), async_checks=(_ok_check,))
    table = check_env.format_results_table(results)
    assert "env_config" in table
    assert "dummy_service" in table
    assert "2/2 passed, 0 failed" in table
