"""
Unit tests for extract_findings (grounding verification, anti-prompt injection, budget tracking) (W3-7).
Runs offline with fake LLM service.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.models.budget import SessionBudget
from app.models.schemas import Entity, ExtractedFinding, ExtractedKnowledge
from app.services.llm_service import LLMResult
from app.tools.extract_findings import extract_key_findings, is_evidence_grounded_in_text


def test_is_evidence_grounded_in_text_matches_substring() -> None:
    doc = """
    Direct Preference Optimization (DPO) optimizes the language model policy directly
    using human preferences without a separate reward model or RL.
    """
    valid_ev = "without a separate reward model or RL."
    assert is_evidence_grounded_in_text(valid_ev, doc) is True

    # Multi-line / whitespace variations
    valid_ev_multiline = "policy directly\nusing human preferences"
    assert is_evidence_grounded_in_text(valid_ev_multiline, doc) is True


def test_is_evidence_grounded_in_text_rejects_hallucinations() -> None:
    doc = "DPO achieves 92.5% accuracy on GSM8k."
    fake_ev = "DPO achieves 99.9% accuracy on MATH benchmark."
    assert is_evidence_grounded_in_text(fake_ev, doc) is False

    # Too short or empty
    assert is_evidence_grounded_in_text("hi", doc) is False
    assert is_evidence_grounded_in_text("   ", doc) is False


async def test_extract_findings_filters_ungrounded_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    sample_doc = (
        "Multi-Head Attention allows the model to jointly attend to information "
        "from different representation subspaces at different positions."
    )

    # Fake LLM returns 1 grounded finding and 1 hallucinated finding
    finding_grounded = ExtractedFinding(
        claim="Multi-head attention attends to different subspaces simultaneously.",
        evidence="allows the model to jointly attend to information from different representation subspaces",
        source_ids=[],
        confidence_score=0.95,
    )
    finding_hallucinated = ExtractedFinding(
        claim="Multi-head attention uses 128 heads in the base model.",
        evidence="uses 128 heads in the base model",  # NOT in sample_doc!
        source_ids=[],
        confidence_score=0.9,
    )

    fake_knowledge = ExtractedKnowledge(
        findings=[finding_grounded, finding_hallucinated],
        entities=[Entity(name="Multi-Head Attention", type="Technology", description="Attention mechanism")],
        citations=["Vaswani et al."],
    )

    class _FakeLLMService:
        async def generate_structured(self, **kwargs: Any) -> LLMResult[ExtractedKnowledge]:
            # Verify anti-prompt injection delimiters exist in prompt
            prompt = kwargs.get("prompt", "")
            assert "<<<DOCUMENT_DATA_START>>>" in prompt
            assert "<<<DOCUMENT_DATA_END>>>" in prompt

            budget: SessionBudget | None = kwargs.get("budget")
            if budget is not None:
                budget.record_tokens(50, 100)

            return LLMResult(
                data=fake_knowledge,
                input_tokens=50,
                output_tokens=100,
                total_tokens=150,
                model="test-model",
            )

    import app.tools.extract_findings as ef_mod
    monkeypatch.setattr(ef_mod, "llm_service", _FakeLLMService())

    budget = SessionBudget()
    result = await extract_key_findings(
        document_text=sample_doc,
        research_question="How does attention work?",
        source_ids=["REF_1"],
        budget=budget,
        strict_grounding=True,
    )

    # Hallucinated finding must be filtered out! Only 1 finding survives
    assert len(result.findings) == 1
    surviving = result.findings[0]
    assert surviving.claim == finding_grounded.claim
    assert surviving.source_ids == ["REF_1"]  # Deterministically bound to REF_1!

    # Entities and citations remain
    assert len(result.entities) == 1
    assert result.entities[0].name == "Multi-Head Attention"
    assert len(result.citations) == 1

    # Budget was tracked
    assert budget.tokens_used == 150


async def test_extract_findings_accepts_injected_llm() -> None:
    sample_doc = "Qdrant uses HNSW graphs for fast approximate nearest neighbor search."
    expected = ExtractedKnowledge(
        findings=[
            ExtractedFinding(
                claim="Qdrant uses HNSW graphs for fast ANN search.",
                evidence="Qdrant uses HNSW graphs for fast approximate nearest neighbor search.",
                source_ids=[],
                confidence_score=0.92,
            )
        ],
        entities=[],
        citations=[],
    )

    class _InjectedLLM:
        def __init__(self) -> None:
            self.called = False

        async def generate_structured(self, **kwargs: Any) -> LLMResult[ExtractedKnowledge]:
            self.called = True
            return LLMResult(data=expected, input_tokens=20, output_tokens=30, total_tokens=50, model="fake")

    injected = _InjectedLLM()
    result = await extract_key_findings(
        document_text=sample_doc,
        research_question="How does Qdrant index vectors?",
        source_ids=["REF_7"],
        llm=injected,  # type: ignore[arg-type]
    )
    assert injected.called is True
    assert len(result.findings) == 1
    assert result.findings[0].source_ids == ["REF_7"]
