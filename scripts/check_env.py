"""
Environment smoke test (W3-0).

Checks configuration loaded from `.env` via `pydantic-settings`:
1. Required `.env` keys populated (no missing secrets)
2. Gemini LLM (`GEMINI_MODEL`) responds to a minimal prompt
3. Gemini Embedding (`EMBEDDING_MODEL`) returns a vector of `EMBEDDING_DIM` (768) floats
4. Tavily search API responds
5. Semantic Scholar API responds (warns if running on shared unauthenticated pool)
6. PostgreSQL connection (`SELECT 1`)
7. Qdrant connection (`get_collections`)
8. Neo4j connection (`RETURN 1`, skipped as SKIP when `ENABLE_NEO4J=false`)

Usage (from repo root or `backend/`):
    python scripts/check_env.py
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

# Ensure `backend/` is importable whether invoked from repo root or `backend/`
_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_DIR = _REPO_ROOT / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

# Windows + psycopg async requires SelectorEventLoop
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.config import Settings, settings  # noqa: E402


@dataclass
class CheckResult:
    """Outcome of a single environment check."""

    name: str
    status: str  # "OK" | "FAIL" | "WARN" | "SKIP"
    detail: str

    @property
    def passed(self) -> bool:
        return self.status in ("OK", "WARN", "SKIP")


def check_required_env(cfg: Settings) -> CheckResult:
    """Verify required secrets and model settings are present in `.env`."""
    missing: list[str] = []
    llm_provider = cfg.llm_provider.strip().lower()
    emb_provider = cfg.embedding_provider.strip().lower()
    uses_gemini = llm_provider not in ("claude", "anthropic", "openai") or emb_provider != "openai"
    uses_openai = llm_provider == "openai" or emb_provider == "openai"
    if uses_gemini and not cfg.google_api_key:
        missing.append("GOOGLE_API_KEY")
    if uses_openai and not cfg.openai_api_key.strip():
        missing.append("OPENAI_API_KEY")
    if not cfg.tavily_api_key:
        missing.append("TAVILY_API_KEY")
    if not cfg.postgres_password and not cfg.postgres_url_override:
        missing.append("POSTGRES_PASSWORD")
    if cfg.enable_neo4j and not cfg.neo4j_password:
        missing.append("NEO4J_PASSWORD")

    if missing:
        return CheckResult(
            name="env_config",
            status="FAIL",
            detail=f"Missing in .env: {', '.join(missing)}",
        )
    if cfg.embedding_dim != 768:
        return CheckResult(
            name="env_config",
            status="FAIL",
            detail=f"EMBEDDING_DIM={cfg.embedding_dim} (spec requires 768)",
        )
    return CheckResult(
        name="env_config",
        status="OK",
        detail=f"LLM={_active_llm_model(cfg)}, Emb={_active_embedding_model(cfg)} ({cfg.embedding_dim}d)",
    )


def _active_llm_model(cfg: Settings) -> str:
    provider = cfg.llm_provider.strip().lower()
    if provider in ("claude", "anthropic"):
        return f"claude:{cfg.claude_model}"
    if provider == "openai":
        return f"openai:{cfg.openai_model}"
    return cfg.gemini_model


def _active_embedding_model(cfg: Settings) -> str:
    if cfg.embedding_provider.strip().lower() == "openai":
        return f"openai:{cfg.openai_embedding_model}"
    return cfg.embedding_model


async def check_gemini_llm(cfg: Settings) -> CheckResult:
    """Send 1 minimal prompt to Gemini LLM via `google-genai`."""
    if cfg.llm_provider.strip().lower() == "openai":
        # Don't burn the (small) Gemini free-tier quota when Gemini is not the active LLM.
        return CheckResult("gemini_llm", "SKIP", "LLM_PROVIDER=openai")
    if not cfg.google_api_key:
        return CheckResult("gemini_llm", "FAIL", "GOOGLE_API_KEY is empty")
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=cfg.google_api_key)
        resp = await asyncio.to_thread(
            client.models.generate_content,
            model=cfg.gemini_model,
            contents="Reply with the single word OK.",
            config=types.GenerateContentConfig(max_output_tokens=16, temperature=0.0),
        )
        text = (resp.text or "").strip()
        if not text:
            return CheckResult("gemini_llm", "FAIL", f"{cfg.gemini_model} returned empty text")
        return CheckResult("gemini_llm", "OK", f"{cfg.gemini_model} -> {text[:30]!r}")
    except Exception as exc:
        return CheckResult("gemini_llm", "FAIL", f"{type(exc).__name__}: {exc}")


async def check_claude_llm(cfg: Settings) -> CheckResult:
    """Send 1 minimal prompt to Anthropic Claude when CLAUDE_API_KEY is configured."""
    if not cfg.claude_api_key.strip():
        if cfg.llm_provider.strip().lower() in ("claude", "anthropic"):
            return CheckResult("claude_llm", "FAIL", "LLM_PROVIDER=claude but CLAUDE_API_KEY is empty")
        return CheckResult("claude_llm", "SKIP", "CLAUDE_API_KEY not set (optional)")
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=cfg.claude_api_key.strip())
        resp = await asyncio.to_thread(
            lambda: client.messages.create(
                model=cfg.claude_model,
                max_tokens=16,
                messages=[{"role": "user", "content": "Reply with exactly: OK"}],
            )
        )
        text = "".join(
            getattr(b, "text", "") for b in (resp.content or []) if getattr(b, "type", None) == "text"
        ).strip()
        if not text:
            return CheckResult("claude_llm", "FAIL", f"{cfg.claude_model} returned empty text")
        return CheckResult(
            "claude_llm",
            "OK",
            f"{cfg.claude_model} (judge={cfg.claude_judge_model}) -> {text[:30]!r}",
        )
    except Exception as exc:
        return CheckResult("claude_llm", "FAIL", f"{type(exc).__name__}: {exc}")


async def check_openai_llm(cfg: Settings) -> CheckResult:
    """Send 1 minimal prompt to OpenAI when LLM_PROVIDER=openai (or a key is configured)."""
    if not cfg.openai_api_key.strip():
        if cfg.llm_provider.strip().lower() == "openai":
            return CheckResult("openai_llm", "FAIL", "LLM_PROVIDER=openai but OPENAI_API_KEY is empty")
        return CheckResult("openai_llm", "SKIP", "OPENAI_API_KEY not set (optional)")
    try:
        from app.services.llm_service import LLMService

        result = await LLMService(provider="openai", model=cfg.openai_model).generate_text(
            "Reply with the single word OK.", max_output_tokens=256
        )
        text = result.data.strip()
        if not text:
            return CheckResult("openai_llm", "FAIL", f"{cfg.openai_model} returned empty text")
        return CheckResult("openai_llm", "OK", f"{cfg.openai_model} -> {text[:30]!r}")
    except Exception as exc:
        return CheckResult("openai_llm", "FAIL", f"{type(exc).__name__}: {exc}")


async def check_openai_embedding(cfg: Settings) -> CheckResult:
    """Embed 1 string via OpenAI when EMBEDDING_PROVIDER=openai and verify 768 dims."""
    if cfg.embedding_provider.strip().lower() != "openai":
        return CheckResult("openai_embedding", "SKIP", "EMBEDDING_PROVIDER is not openai")
    if not cfg.openai_api_key.strip():
        return CheckResult("openai_embedding", "FAIL", "OPENAI_API_KEY is empty")
    try:
        import openai

        client = openai.OpenAI(api_key=cfg.openai_api_key.strip(), base_url=cfg.openai_base_url.strip() or None)
        resp = await asyncio.to_thread(
            lambda: client.embeddings.create(
                model=cfg.openai_embedding_model,
                input="deep research agent smoke test",
                dimensions=cfg.embedding_dim,
            )
        )
        dim = len(resp.data[0].embedding) if resp.data else 0
        if dim != cfg.embedding_dim:
            return CheckResult("openai_embedding", "FAIL", f"Expected {cfg.embedding_dim} dims, got {dim}")
        return CheckResult("openai_embedding", "OK", f"{cfg.openai_embedding_model} -> {dim} dims")
    except Exception as exc:
        return CheckResult("openai_embedding", "FAIL", f"{type(exc).__name__}: {exc}")


async def check_gemini_embedding(cfg: Settings) -> CheckResult:
    """Embed 1 string and verify the vector has exactly `cfg.embedding_dim` (768) floats."""
    if cfg.embedding_provider.strip().lower() == "openai":
        return CheckResult("gemini_embedding", "SKIP", "EMBEDDING_PROVIDER=openai")
    if not cfg.google_api_key:
        return CheckResult("gemini_embedding", "FAIL", "GOOGLE_API_KEY is empty")
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=cfg.google_api_key)
        resp = await asyncio.to_thread(
            client.models.embed_content,
            model=cfg.embedding_model,
            contents="deep research agent smoke test",
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_DOCUMENT",
                output_dimensionality=cfg.embedding_dim,
            ),
        )
        embeddings = resp.embeddings or []
        values = embeddings[0].values if embeddings else None
        dim = len(values) if values else 0
        if dim != cfg.embedding_dim:
            return CheckResult(
                "gemini_embedding",
                "FAIL",
                f"Expected {cfg.embedding_dim} dims, got {dim}",
            )
        return CheckResult(
            "gemini_embedding",
            "OK",
            f"{cfg.embedding_model} -> {dim} dims",
        )
    except Exception as exc:
        return CheckResult("gemini_embedding", "FAIL", f"{type(exc).__name__}: {exc}")


async def check_tavily(cfg: Settings) -> CheckResult:
    """Run 1 minimal Tavily search."""
    if not cfg.tavily_api_key:
        return CheckResult("tavily", "FAIL", "TAVILY_API_KEY is empty")
    try:
        from tavily import AsyncTavilyClient

        client = AsyncTavilyClient(api_key=cfg.tavily_api_key)
        resp = await client.search(query="LangGraph state machine", max_results=1)
        results = resp.get("results", []) if isinstance(resp, dict) else []
        return CheckResult("tavily", "OK", f"returned {len(results)} result(s)")
    except Exception as exc:
        return CheckResult("tavily", "FAIL", f"{type(exc).__name__}: {exc}")


async def check_semantic_scholar(cfg: Settings) -> CheckResult:
    """Query Semantic Scholar Graph API for 1 paper."""
    import httpx

    headers: dict[str, str] = {}
    if cfg.semantic_scholar_api_key:
        headers["x-api-key"] = cfg.semantic_scholar_api_key

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                "https://api.semanticscholar.org/graph/v1/paper/search",
                params={"query": "Attention Is All You Need", "limit": 1, "fields": "title,year"},
                headers=headers,
            )
        if resp.status_code == 200:
            data = resp.json().get("data", [])
            key_note = "with API key" if cfg.semantic_scholar_api_key else "shared pool (no key)"
            status = "OK" if cfg.semantic_scholar_api_key else "WARN"
            return CheckResult(
                "semantic_scholar",
                status,
                f"HTTP 200 ({len(data)} paper, {key_note})",
            )
        if resp.status_code == 429 and not cfg.semantic_scholar_api_key:
            return CheckResult(
                "semantic_scholar",
                "WARN",
                "HTTP 429 on shared pool; set SEMANTIC_SCHOLAR_API_KEY in .env",
            )
        return CheckResult(
            "semantic_scholar",
            "FAIL",
            f"HTTP {resp.status_code}: {resp.text[:120]}",
        )
    except Exception as exc:
        return CheckResult("semantic_scholar", "FAIL", f"{type(exc).__name__}: {exc}")


async def check_postgres(cfg: Settings) -> CheckResult:
    """Connect to PostgreSQL and execute `SELECT 1`."""
    if not cfg.postgres_password and not cfg.postgres_url_override:
        return CheckResult("postgres", "FAIL", "POSTGRES_PASSWORD is empty")
    try:
        import psycopg

        conn = await psycopg.AsyncConnection.connect(cfg.postgres_dsn, connect_timeout=5)
        async with conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                row = await cur.fetchone()
        if row != (1,):
            return CheckResult("postgres", "FAIL", f"Unexpected SELECT 1 result: {row!r}")
        return CheckResult(
            "postgres",
            "OK",
            f"{cfg.postgres_host}:{cfg.postgres_port}/{cfg.postgres_db}",
        )
    except Exception as exc:
        return CheckResult("postgres", "FAIL", f"{type(exc).__name__}: {exc}")


async def check_qdrant(cfg: Settings) -> CheckResult:
    """Connect to Qdrant and list collections."""
    try:
        from qdrant_client import AsyncQdrantClient

        client = AsyncQdrantClient(url=cfg.qdrant_url, timeout=5)
        try:
            cols = await client.get_collections()
            names = [c.name for c in cols.collections]
        finally:
            await client.close()
        return CheckResult("qdrant", "OK", f"{cfg.qdrant_url} (collections: {names})")
    except Exception as exc:
        return CheckResult("qdrant", "FAIL", f"{type(exc).__name__}: {exc}")


async def check_neo4j(cfg: Settings) -> CheckResult:
    """Connect to Neo4j and run `RETURN 1` (or SKIP when `ENABLE_NEO4J=false`)."""
    if not cfg.enable_neo4j:
        return CheckResult("neo4j", "SKIP", "ENABLE_NEO4J=false (graph disabled)")
    if not cfg.neo4j_password:
        return CheckResult("neo4j", "FAIL", "NEO4J_PASSWORD is empty")
    try:
        from neo4j import AsyncGraphDatabase

        driver = AsyncGraphDatabase.driver(
            cfg.neo4j_uri,
            auth=(cfg.neo4j_user, cfg.neo4j_password),
            connection_timeout=5.0,
        )
        try:
            async with driver.session(database=cfg.neo4j_database) as session:
                result = await session.run("RETURN 1 AS n")
                record = await result.single()
                val = record["n"] if record else None
        finally:
            await driver.close()
        if val != 1:
            return CheckResult("neo4j", "FAIL", f"Unexpected RETURN 1 result: {val!r}")
        return CheckResult(
            "neo4j",
            "OK",
            f"{cfg.neo4j_uri} (db={cfg.neo4j_database}) as {cfg.neo4j_user}",
        )
    except Exception as exc:
        return CheckResult("neo4j", "FAIL", f"{type(exc).__name__}: {exc}")


CheckFn = Callable[[Settings], Awaitable[CheckResult]]

DEFAULT_ASYNC_CHECKS: tuple[CheckFn, ...] = (
    check_gemini_llm,
    check_claude_llm,
    check_openai_llm,
    check_gemini_embedding,
    check_openai_embedding,
    check_tavily,
    check_semantic_scholar,
    check_postgres,
    check_qdrant,
    check_neo4j,
)


async def run_all_checks(
    cfg: Settings | None = None,
    async_checks: tuple[CheckFn, ...] = DEFAULT_ASYNC_CHECKS,
) -> list[CheckResult]:
    """Run the env config check plus all service checks and return results in order."""
    active_cfg = cfg or settings
    results: list[CheckResult] = [check_required_env(active_cfg)]
    for check in async_checks:
        results.append(await check(active_cfg))
    return results


def format_results_table(results: list[CheckResult]) -> str:
    """Render check results as an aligned ASCII table."""
    name_w = max(len(r.name) for r in results) if results else 10
    status_w = 6
    lines = [
        f"{'Check':<{name_w}}  {'Status':<{status_w}}  Detail",
        f"{'-' * name_w}  {'-' * status_w}  {'-' * 50}",
    ]
    for r in results:
        lines.append(f"{r.name:<{name_w}}  {r.status:<{status_w}}  {r.detail}")
    failed = sum(1 for r in results if not r.passed)
    lines.append(f"{'-' * name_w}  {'-' * status_w}  {'-' * 50}")
    lines.append(f"Summary: {len(results) - failed}/{len(results)} passed, {failed} failed.")
    return "\n".join(lines)


async def _amain() -> int:
    results = await run_all_checks()
    print(format_results_table(results))
    return 0 if all(r.passed for r in results) else 1


def main() -> int:
    return asyncio.run(_amain())


if __name__ == "__main__":
    raise SystemExit(main())
