"""
Offline Unit Tests for Week 7 Deliverables (W7-1, W7-3, W7-4).

Verifies:
- W7-4: GoldenReplayStore & offline LangGraph execution of recorded TC01/TC02/TC10 without network
- W7-3: RateLimitAndSecurityMiddleware (429 enforcement, Retry-After, security headers, /health exempt)
- W7-1: Production Docker packaging files hygiene (non-root user, auto-migration, .env excluded)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.api.middleware import RateLimitAndSecurityMiddleware
from app.graph.nodes.extractor import extractor_node
from app.graph.nodes.planner import planner_node
from app.graph.nodes.reader import reader_node
from app.graph.nodes.reflector import reflector_node
from app.graph.nodes.searcher import searcher_node
from app.graph.nodes.synthesizer import synthesizer_node
from app.services.golden_replay import (
    GoldenReplayLLM,
    GoldenReplayStore,
    build_golden_tool_doubles,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


# ── W7-4: Offline Golden-Run Replay Tests ──


def test_golden_replay_store_loads_and_matches_tc01_tc02_tc10() -> None:
    store = GoldenReplayStore()
    ids = [c["tc_id"] for c in store.available_cases]
    assert {"TC01", "TC02", "TC10"}.issubset(set(ids))

    r1 = store.match_query("Compare LangGraph, CrewAI, and AutoGen")
    assert r1["tc_id"] == "TC01"
    r2 = store.match_query("Tổng quan cơ chế Attention và Transformer")
    assert r2["tc_id"] == "TC02"
    r10 = store.match_query("Ứng dụng Mamba kết hợp Quantum Gravity 2025")
    assert r10["tc_id"] == "TC10"

    graph_payload = store.build_graph_payload("TC01")
    assert graph_payload["enabled"] is True
    assert len(graph_payload["nodes"]) > 0


@pytest.mark.asyncio
async def test_golden_replay_full_offline_pipeline_and_rewrite() -> None:
    store = GoldenReplayStore()
    llm = GoldenReplayLLM(store, delay_scale=0.0)
    doubles = build_golden_tool_doubles(store, delay_scale=0.0)

    class _MockQdrant:
        async def ingest_document(self, **kwargs: Any) -> int:
            return 3

        async def search(self, session_id: str, query_text: str, top_k: int = 5) -> list[dict[str, Any]]:
            return await doubles["qdrant_search"](session_id, query_text, top_k)

    state: dict[str, Any] = {
        "session_id": "offline_demo_tc01",
        "research_question": "Compare LangGraph, CrewAI, and AutoGen",
        "depth": "standard",
        "max_loops": 2,
        "max_rewrites": 2,
    }

    p_out = await planner_node(state, llm=llm)  # type: ignore[arg-type]
    assert p_out["status"] == "WAITING_PLAN_APPROVAL"
    assert len(p_out["research_plan"]) >= 3
    state.update(p_out)

    s_out = await searcher_node(
        state,
        search_papers_fn=doubles["search_papers"],
        search_web_fn=doubles["search_web"],
    )
    assert len(s_out["sources"]) > 0
    state.update(s_out)
    state["approved_source_ids"] = [s.source_id for s in state["sources"]]

    r_out = await reader_node(
        state,
        read_url_fn=doubles["read_url"],
        qdrant=_MockQdrant(),  # type: ignore[arg-type]
    )
    assert len(r_out["documents"]) > 0
    state.update(r_out)

    e_out = await extractor_node(
        state,
        qdrant=_MockQdrant(),  # type: ignore[arg-type]
        extract_findings_fn=doubles["extract"],
    )
    assert len(e_out["findings"]) > 0
    state.update(e_out)

    ref_out = await reflector_node(state, llm=llm)  # type: ignore[arg-type]
    assert ref_out["coverage_score"] >= 0.75
    state.update(ref_out)

    syn_out = await synthesizer_node(state, llm=llm, verify_links=False)  # type: ignore[arg-type]
    assert syn_out["status"] == "WAITING_REPORT_APPROVAL"
    assert len(syn_out["report"]) > 500
    assert syn_out["citation_audit"]["citation_validity_rate"] == 1.0

    # Verify HITL 3 rewrite works offline in golden replay mode
    state["report_draft"] = syn_out["report"]
    state["review_feedback"] = "Bổ sung nhấn mạnh về checkpointing"
    state["rewrite_sections"] = ["Tóm tắt Điều hành"]
    rewritten = await synthesizer_node(state, llm=llm, verify_links=False)  # type: ignore[arg-type]
    assert "Bản hiệu chỉnh #1" in rewritten["report"]


# ── W7-3: Rate Limiting & Security Headers Tests ──


@pytest.mark.asyncio
async def test_rate_limit_and_security_headers_middleware() -> None:
    test_app = FastAPI()
    test_app.add_middleware(RateLimitAndSecurityMiddleware, requests_per_minute=2, window_seconds=60.0)

    @test_app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "healthy"}

    @test_app.get("/api/v1/ping")
    async def ping() -> dict[str, str]:
        return {"pong": "ok"}

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # First 2 API calls succeed with security headers
        r1 = await client.get("/api/v1/ping")
        r2 = await client.get("/api/v1/ping")
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r1.headers.get("X-Content-Type-Options") == "nosniff"
        assert r1.headers.get("X-Frame-Options") == "DENY"

        # 3rd API call within window triggers 429 + Retry-After
        r3 = await client.get("/api/v1/ping")
        assert r3.status_code == 429
        assert int(r3.headers.get("Retry-After", "0")) >= 1

        # /health remains exempt from rate limiting
        h = await client.get("/health")
        assert h.status_code == 200


# ── W7-1: Production Docker Packaging Hygiene Tests ──


def test_w7_docker_packaging_files_present_and_hardened() -> None:
    backend_df = (REPO_ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    backend_ep = (REPO_ROOT / "backend" / "entrypoint.sh").read_text(encoding="utf-8")
    backend_di = (REPO_ROOT / "backend" / ".dockerignore").read_text(encoding="utf-8")
    frontend_df = (REPO_ROOT / "frontend" / "Dockerfile").read_text(encoding="utf-8")
    compose_prod = (REPO_ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")

    assert "USER mowsis" in backend_df
    assert "HEALTHCHECK" in backend_df
    assert "alembic upgrade head" in backend_ep
    assert ".env" in backend_di
    assert "nginx" in frontend_df.lower()
    assert "service_healthy" in compose_prod
    assert "POSTGRES_PASSWORD:?" in compose_prod
    assert "NEO4J_PASSWORD:?" in compose_prod
