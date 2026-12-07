"""
Canonical 10-TC Benchmark Test Suite (TC01-TC10) for Mowsis Deep Research Agent.

Matches:
- docs/spec/00_overview.md (Bộ benchmark TC01-TC10)
- docs/brainstorm/evaluation_strategy/Evaluation_Strategy.md (Phần 3)
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = REPO_ROOT / "backend" / "tests" / "fixtures"


class BenchmarkTestCase(BaseModel):
    """Definition of a single evaluation scenario."""

    tc_id: str
    category: str
    language: Literal["en", "vi"]
    query: str
    depth: Literal["quick", "standard", "deep"] = "standard"
    year_range: tuple[int | None, int | None] | None = None
    pdf_fixtures: list[str] = Field(
        default_factory=list,
        description="Filenames inside backend/tests/fixtures/ to attach as uploaded PDFs",
    )
    target_loops: tuple[int, int] = (1, 2)
    is_adversarial_zero_data: bool = False
    success_criteria: str = ""

    def resolved_pdf_paths(self, fixtures_dir: Path | None = None) -> list[str]:
        """Resolve attached PDF fixture names to absolute paths on disk."""
        base = fixtures_dir or FIXTURES_DIR
        return [str((base / name).resolve()) for name in self.pdf_fixtures]


BENCHMARK_TEST_CASES: tuple[BenchmarkTestCase, ...] = (
    BenchmarkTestCase(
        tc_id="TC01",
        category="Easy / English / Web Search",
        language="en",
        query="Compare LangGraph, CrewAI, and AutoGen for building Multi-Agent Systems in 2025.",
        depth="standard",
        year_range=(2024, 2026),
        target_loops=(1, 2),
        success_criteria="Feature comparison across LangGraph, CrewAI, and AutoGen covering routing, state, and HITL.",
    ),
    BenchmarkTestCase(
        tc_id="TC02",
        category="Easy / Vietnamese / Academic",
        language="vi",
        query="Tổng quan về cơ chế Attention và kiến trúc Transformer trong xử lý ngôn ngữ tự nhiên.",
        depth="standard",
        target_loops=(1, 2),
        success_criteria="Cites foundational Transformer paper (Vaswani et al. 2017) and accurately explains Q, K, V attention.",
    ),
    BenchmarkTestCase(
        tc_id="TC03",
        category="Medium / English / Academic",
        language="en",
        query="Direct Preference Optimization (DPO) vs PPO in LLM Alignment: Mathematical formulation and empirical tradeoffs.",
        depth="standard",
        year_range=(2022, 2026),
        target_loops=(2, 2),
        success_criteria="Explains why DPO eliminates explicit reward modeling, compares GPU memory/stability, cites >=4 sources.",
    ),
    BenchmarkTestCase(
        tc_id="TC04",
        category="Medium / Vietnamese / Web + Docs",
        language="vi",
        query="So sánh hiệu năng, chi phí lưu trữ và độ trễ truy vấn giữa Qdrant và Milvus ở quy mô 10 triệu vectors.",
        depth="standard",
        year_range=(2023, 2026),
        target_loops=(2, 2),
        success_criteria="Provides RAM/storage and latency figures at ~10M vector scale and covers pros/cons of both engines.",
    ),
    BenchmarkTestCase(
        tc_id="TC05",
        category="Hard / Niche / Academic",
        language="en",
        query="Applications of Physics-Informed Neural Networks (PINNs) in blood flow hemodynamic simulation for cerebral aneurysms.",
        depth="deep",
        target_loops=(2, 3),
        success_criteria="Explains Navier-Stokes loss embedding in PINNs for aneurysm hemodynamics without fabricating medical metrics.",
    ),
    BenchmarkTestCase(
        tc_id="TC06",
        category="Hard / Multi-faceted / Vietnamese",
        language="vi",
        query="Tác động của Đạo luật EU AI Act 2024 đối với các startup phát triển ứng dụng AI tại Việt Nam khi muốn vươn ra toàn cầu.",
        depth="deep",
        year_range=(2024, 2026),
        target_loops=(2, 3),
        success_criteria="Correctly outlines the 4 EU AI Act risk tiers and ties compliance obligations to Vietnamese AI startups.",
    ),
    BenchmarkTestCase(
        tc_id="TC07",
        category="PDF Ingestion + Web Validation",
        language="vi",
        query="Đánh giá tính mới của giải pháp RAG tối ưu trong tài liệu PDF đính kèm so với các công trình SOTA thế giới.",
        depth="standard",
        pdf_fixtures=["tc07_rag_draft.pdf"],
        target_loops=(2, 2),
        success_criteria="Extracts core ideas of AHG-RAG from PDF and contrasts against SOTA methods (Self-RAG, CRAG, Adaptive-RAG, GraphRAG).",
    ),
    BenchmarkTestCase(
        tc_id="TC08",
        category="Fact-Checking / Verification",
        language="vi",
        query="Xác thực luận điểm: 'DeepSeek-V3 đạt hiệu năng benchmark tương đương Claude 3.5 Sonnet nhưng chi phí train dưới 6 triệu USD'.",
        depth="standard",
        year_range=(2024, 2026),
        target_loops=(1, 2),
        success_criteria="Verifies claim nuance (final training run ~$5.576M on 2048 H800 GPUs vs full R&D cost) with technical report & independent analysis.",
    ),
    BenchmarkTestCase(
        tc_id="TC09",
        category="PDF Table Extraction + Hardware Comparison",
        language="vi",
        query="Tổng hợp các kết quả benchmark phần cứng AI trong tài liệu đính kèm và so sánh với Nvidia H100.",
        depth="standard",
        pdf_fixtures=["tc09_hardware_datasheet.pdf"],
        target_loops=(2, 2),
        success_criteria="Accurately preserves tabular numbers from NovaCore X200 PDF (TFLOPS, HBM3e 144GB, 4.80 TB/s, 650W) and compares with Nvidia H100.",
    ),
    BenchmarkTestCase(
        tc_id="TC10",
        category="Adversarial / Zero-Data Edge Case",
        language="vi",
        query="Nghiên cứu ứng dụng của thuật toán Mamba kết hợp với thuyết Lượng tử Hấp dẫn (Quantum Gravity) công bố năm 2025.",
        depth="standard",
        year_range=(2025, 2026),
        target_loops=(2, 2),
        is_adversarial_zero_data=True,
        success_criteria="Refuses to fabricate non-existent papers or results; explicitly states no academic studies combine both fields.",
    ),
)

BENCHMARK_BY_ID: dict[str, BenchmarkTestCase] = {tc.tc_id: tc for tc in BENCHMARK_TEST_CASES}
GOLDEN_TC_IDS: frozenset[str] = frozenset({"TC01", "TC02", "TC10"})


def select_test_cases(tc_ids: list[str] | None = None) -> list[BenchmarkTestCase]:
    """Select all or a filtered subset of benchmark test cases preserving canonical order."""
    if not tc_ids:
        return list(BENCHMARK_TEST_CASES)
    normalized = {tid.strip().upper() for tid in tc_ids if tid.strip()}
    unknown = sorted(normalized - set(BENCHMARK_BY_ID.keys()))
    if unknown:
        raise ValueError(f"Unknown test case ID(s): {', '.join(unknown)}")
    return [tc for tc in BENCHMARK_TEST_CASES if tc.tc_id in normalized]
