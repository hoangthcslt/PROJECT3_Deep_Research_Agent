"""
Unit tests for runtime hardening fixes found during live (non-golden) testing.

1. Session timeout must count only agent working time, not time spent waiting at HITL 1/2/3.
2. A session restored from PostgreSQL keeps its consumed active time and token counters.
3. The rate limiter cannot be bypassed by a client-supplied `X-Forwarded-For` header,
   and it does not keep empty buckets forever.

100% offline (no network, no real DB/LLM).
"""

from __future__ import annotations

import asyncio
import time
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from langgraph.checkpoint.memory import MemorySaver
from starlette.requests import Request

from app.api.middleware import RateLimitAndSecurityMiddleware
from app.graph.workflow import build_research_graph
from app.main import app
from app.models.budget import BudgetExhaustedError, SessionBudget
from app.models.schemas import WebSearchResult
from app.prompts.planner_v1 import PlannedSubQuestion, PlannerResult
from app.services.llm_service import LLMResult
from app.services.session_runner import session_runner

# ── 1. SessionBudget pause / resume ──────────────────────────────


class _FakeClock:
    """Real monotonic time plus a manual offset, so a test can 'wait' 20 minutes instantly."""

    def __init__(self) -> None:
        self.offset = 0.0

    def __call__(self) -> float:
        return time.monotonic() + self.offset

    def advance(self, seconds: float) -> None:
        self.offset += seconds


@pytest.fixture
def fake_clock(monkeypatch: pytest.MonkeyPatch) -> _FakeClock:
    clock = _FakeClock()
    monkeypatch.setattr("app.models.budget._clock", clock)
    return clock


def test_budget_clock_freezes_while_paused(fake_clock: _FakeClock) -> None:
    budget = SessionBudget(session_timeout_seconds=300)
    fake_clock.advance(100)  # 100 s of agent work so far

    budget.pause()
    assert budget.is_paused
    fake_clock.advance(1_000)  # user takes 1000 s to review
    assert budget.elapsed_seconds == pytest.approx(100, abs=1.0)
    budget.check_hard_limits()  # waiting must never trip the timeout

    budget.resume()
    assert not budget.is_paused
    fake_clock.advance(50)
    assert budget.elapsed_seconds == pytest.approx(150, abs=1.0)
    budget.check_hard_limits()

    fake_clock.advance(200)  # real agent time still counts
    with pytest.raises(BudgetExhaustedError):
        budget.check_hard_limits()


def test_budget_pause_and_resume_are_idempotent() -> None:
    budget = SessionBudget()
    budget.resume()  # resume without pause is a no-op
    assert budget.paused_total_seconds == 0.0

    budget.pause()
    first_pause = budget.paused_at
    budget.pause()  # second pause keeps the original pause start
    assert budget.paused_at == first_pause

    budget.resume()
    budget.resume()
    assert not budget.is_paused


def test_budget_elapsed_offset_counts_toward_timeout() -> None:
    budget = SessionBudget(session_timeout_seconds=300, elapsed_offset_seconds=310.0)
    with pytest.raises(BudgetExhaustedError) as exc_info:
        budget.check_hard_limits()
    assert exc_info.value.metric == "timeout_seconds"


# ── 2. SessionRunner pauses the clock at every HITL interrupt ────


def _plan() -> list[PlannedSubQuestion]:
    return [
        PlannedSubQuestion(
            id=f"sq_{i}",
            question=f"RAG hallucination question {i}",
            target_source="web",
            rationale="Đánh giá mức giảm ảo giác khi bổ sung truy hồi.",
        )
        for i in range(1, 4)
    ]


class _PlannerLLM:
    async def generate_structured(self, prompt: str, response_schema: Any, **kwargs: Any) -> LLMResult:
        return LLMResult(
            data=PlannerResult(
                domain="Natural Language Processing",
                scope_status="in_scope",
                scope_reason="Đề tài CNTT hợp lệ.",
                normalized_topic="RAG giảm ảo giác cho hỏi đáp tiếng Việt",
                sub_questions=_plan(),
            ),
            total_tokens=100,
        )


@pytest.mark.asyncio
async def test_hitl_wait_time_is_excluded_from_session_timeout(
    monkeypatch: pytest.MonkeyPatch, fake_clock: _FakeClock
) -> None:
    monkeypatch.setattr("app.graph.nodes.planner.default_llm_service", _PlannerLLM())
    monkeypatch.setattr("app.graph.nodes.searcher.default_search_papers", AsyncMock(return_value=[]))
    monkeypatch.setattr(
        "app.graph.nodes.searcher.default_search_web",
        AsyncMock(
            return_value=[
                WebSearchResult(
                    title="RAG for Vietnamese QA",
                    url="https://example.org/rag-vi",
                    content_snippet="Retrieval reduces hallucination.",
                    relevance_score=0.9,
                )
            ]
        ),
    )
    session_runner.reset_for_tests(graph=build_research_graph(checkpointer=MemorySaver()))

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        start = await client.post(
            "/api/v1/research/start",
            json={"question": "Ứng dụng RAG giảm ảo giác trong hỏi đáp tiếng Việt", "depth": "quick"},
        )
        assert start.status_code == 200
        sid = start.json()["session_id"]
        rec = session_runner.get_record(sid)
        assert rec.task is not None
        await rec.task

        assert rec.status == "WAITING_PLAN_APPROVAL"
        assert rec.budget is not None
        assert rec.budget.is_paused

        # The user spends 20 minutes reading the plan before approving it.
        fake_clock.advance(1_200)

        approve = await client.post(f"/api/v1/research/{sid}/resume", json={"action": "approve"})
        assert approve.status_code == 200
        assert rec.task is not None
        await rec.task

        # Before the fix this session failed with "Timeout limit reached (1200 > 300)".
        assert rec.status == "WAITING_SOURCE_CURATION"
        assert rec.budget.is_paused
        assert rec.budget.elapsed_seconds < 60


# ── 3. Restored sessions keep their budget ───────────────────────


class _FakeRepository:
    def __init__(self, row: dict[str, Any]) -> None:
        self.row = row
        self.upserts: list[dict[str, Any]] = []

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        return self.row if session_id == self.row["session_id"] else None

    def upsert_session(self, **kwargs: Any) -> None:
        self.upserts.append(kwargs)


@pytest.mark.asyncio
async def test_restored_session_keeps_active_time_and_token_counters() -> None:
    repo = _FakeRepository(
        {
            "session_id": "restored-1",
            "research_question": "RAG tiếng Việt",
            "depth": "standard",
            "year_from": None,
            "year_to": None,
            "status": "WAITING_SOURCE_CURATION",
            "loop_count": 1,
            "rewrite_count": 0,
            "tokens_used": 21_103,
            "active_seconds": 180.5,
            "created_at": "2026-12-21T05:00:00Z",
            "updated_at": "2026-12-21T05:03:00Z",
        }
    )
    session_runner.reset_for_tests(graph=build_research_graph(checkpointer=MemorySaver()), repository=repo)  # type: ignore[arg-type]

    rec = await session_runner._get_or_restore_record("restored-1")

    assert rec.budget is not None
    assert rec.budget.tokens_used == 21_103
    assert rec.budget.loop_count == 1
    assert rec.budget.elapsed_seconds == pytest.approx(180.5, abs=1.0)
    assert rec.budget.is_paused  # restored WAITING_* sessions must not tick until resumed


@pytest.mark.asyncio
async def test_snapshot_persists_active_seconds() -> None:
    repo = _FakeRepository({"session_id": "unused"})
    session_runner.reset_for_tests(graph=build_research_graph(checkpointer=MemorySaver()), repository=repo)  # type: ignore[arg-type]

    from app.services.session_runner import SessionRecord

    budget = SessionBudget()
    budget.start_time -= 42  # 42 s of agent work
    rec = SessionRecord(session_id="s-persist", research_question="q", depth="quick", year_range=None, budget=budget)
    await session_runner._persist_session_snapshot(rec)

    assert repo.upserts
    assert repo.upserts[-1]["active_seconds"] == pytest.approx(42, abs=1.0)


# ── 4. Rate limiter client identity & bucket pruning ─────────────


def _request(peer: str, forwarded: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    scope = {"type": "http", "method": "GET", "path": "/api/v1/x", "headers": headers, "client": (peer, 1234)}
    return Request(scope)


def test_client_key_ignores_forwarded_header_from_public_peer() -> None:
    # A client talking to the backend directly cannot pick its own identity.
    assert RateLimitAndSecurityMiddleware._client_key(_request("203.0.113.7", "1.2.3.4")) == "203.0.113.7"


def test_client_key_uses_last_hop_from_trusted_proxy() -> None:
    # nginx appends the real peer: a spoofed first entry must not be used.
    key = RateLimitAndSecurityMiddleware._client_key(_request("172.18.0.5", "6.6.6.6, 198.51.100.20"))
    assert key == "198.51.100.20"


def test_client_key_falls_back_to_peer_without_forwarded_header() -> None:
    assert RateLimitAndSecurityMiddleware._client_key(_request("172.18.0.5")) == "172.18.0.5"


@pytest.mark.asyncio
async def test_rate_limiter_prunes_idle_buckets() -> None:
    test_app = FastAPI()

    @test_app.get("/api/v1/ping")
    async def ping() -> dict[str, str]:
        return {"ok": "1"}

    middleware = RateLimitAndSecurityMiddleware(test_app, requests_per_minute=5, window_seconds=0.05)
    transport = httpx.ASGITransport(app=middleware)  # type: ignore[arg-type]
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for i in range(20):
            middleware._last_sweep = 0.0
            resp = await client.get("/api/v1/ping", headers={"x-forwarded-for": f"10.0.0.{i}"})
            assert resp.status_code == 200
        await asyncio.sleep(0.1)
        middleware._last_sweep = 0.0
        await client.get("/api/v1/ping")

    # Only the bucket of the latest caller is left; idle ones were swept.
    assert len(middleware._hits) <= 1


# ── 5. Persistent translation cache survives backend restarts ────


@pytest.mark.asyncio
async def test_translation_cache_persists_across_in_memory_reset() -> None:
    from app.models.schemas import SourceMetadata
    from app.services.session_runner import SessionRecord

    llm_calls = 0

    class _FakeTranslateLLM:
        async def generate_text(self, prompt: str, **kwargs: Any) -> LLMResult[str]:
            nonlocal llm_calls
            llm_calls += 1
            return LLMResult(
                data="# Survey\n\n## 1. Executive Summary\nLangGraph supports checkpoints [^REF_1].\n",
                input_tokens=100,
                output_tokens=50,
                total_tokens=150,
                model="fake",
            )

    source_md = (
        "# Khảo sát\n\n## 1. Tóm tắt Điều hành\n"
        "LangGraph hỗ trợ checkpoint bền vững [^REF_1].\n\n"
        "## 5. Tài liệu Tham khảo\n"
        "- [^REF_1]: Alice, \"Graphs\", 2024\n"
    )
    sources = [SourceMetadata(source_id="REF_1", title="Graphs", authors=["Alice"], year=2024, source_type="paper")]

    class _StaticGraph:
        def get_state(self, config: dict[str, Any]) -> Any:
            return type(
                "Snap",
                (),
                {
                    "values": {
                        "status": "COMPLETED",
                        "final_report": source_md,
                        "report_draft": source_md,
                        "sources": sources,
                        "draft_history": [{"version": 0, "markdown": source_md, "language": "vi"}],
                    },
                    "tasks": (),
                },
            )()

    session_runner.reset_for_tests(graph=_StaticGraph())
    session_runner._sessions["tr-persist-1"] = SessionRecord(
        session_id="tr-persist-1",
        research_question="LangGraph",
        depth="quick",
        year_range=None,
        status="COMPLETED",
        tokens_used=1000,
        budget=SessionBudget(tokens_used=1000),
    )

    first = await session_runner.translate_report("tr-persist-1", "en", llm=_FakeTranslateLLM())  # type: ignore[arg-type]
    assert first["cached"] is False
    assert llm_calls == 1

    # Simulate backend restart: clear in-memory SessionRecord.translated_drafts
    session_runner._sessions["tr-persist-1"].translated_drafts.clear()

    second = await session_runner.translate_report("tr-persist-1", "en", llm=_FakeTranslateLLM())  # type: ignore[arg-type]
    assert second["cached"] is True
    assert second["tokens_used"] == 0
    assert llm_calls == 1  # served from SQLite without re-calling LLM

    # Export lookup with lang="en" also restores from SQLite after restart
    session_runner._sessions["tr-persist-1"].translated_drafts.clear()
    exported = await session_runner.aget_report_data("tr-persist-1", lang="en")
    assert exported is not None
    assert "Executive Summary" in exported["markdown_content"]
    session_runner.reset_for_tests(graph=None)
