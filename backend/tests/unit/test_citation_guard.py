"""
Unit tests for Citation Guardrail (W4-5).
Verifies:
- Extraction of [^REF_X] tags.
- Detection and removal of hallucinated citations.
- Verification of evidence in source documents.
- Link checking fallback logic (HEAD -> GET).
- Flagging of uncited factual claims.
"""

import httpx
import pytest
import respx

from app.guardrails.citation_guard import (
    audit_report_citations,
    check_single_link,
    extract_inline_citations,
    verify_evidence_in_documents,
)
from app.models.schemas import ExtractedFinding, SourceMetadata


def test_extract_inline_citations():
    text = (
        "Multi-Head Attention is effective [^REF_1]. Later models use RoPE [^REF_2] "
        "and FlashAttention [^REF_PDF_3]. Duplicate citation [^REF_1] is ignored."
    )
    citations = extract_inline_citations(text)
    assert citations == {"REF_1", "REF_2", "REF_PDF_3"}


def test_audit_detects_hallucinated_citations():
    report = (
        "# Survey\n\n"
        "Transformers revolutionized NLP [^REF_1]. "
        "A fake study claimed 100% accuracy [^REF_999].\n\n"
        "## 5. References\n"
        "- [^REF_1]: Vaswani et al., 2017\n"
    )
    sources = [
        SourceMetadata(
            source_id="REF_1",
            title="Attention is All You Need",
            source_type="paper",
        )
    ]

    result = audit_report_citations(report, sources)

    assert result.is_valid is False
    assert result.hallucinated_source_ids == ["REF_999"]
    assert result.valid_citations_count == 1
    # Check that [^REF_999] was removed from sanitized report
    assert "[^REF_999]" not in result.sanitized_report
    assert "[^REF_1]" in result.sanitized_report


def test_audit_flags_uncited_claims():
    report = (
        "# Results\n\n"
        "Our model outperforms the benchmark and achieves 95% accuracy without any citation.\n"
        "Another sentence with citation achieves great latency [^REF_1].\n"
    )
    sources = [
        SourceMetadata(
            source_id="REF_1",
            title="SpeedyNet",
            source_type="paper",
        )
    ]

    result = audit_report_citations(report, sources, check_uncited=True)

    assert len(result.uncited_claim_sentences) >= 1
    assert any("outperforms" in s for s in result.uncited_claim_sentences)


def test_verify_evidence_in_documents():
    documents = [
        {
            "source_id": "REF_1",
            "content": "FlashAttention scales linearly with sequence length by tiling KV blocks in SRAM.",
        },
        {
            "source_id": "REF_2",
            "content": "DPO eliminates the need to train a separate reward model for RLHF.",
        },
    ]

    findings = [
        ExtractedFinding(
            claim="FlashAttention optimizes SRAM usage",
            evidence="tiling KV blocks in SRAM",
            source_ids=["REF_1"],
            confidence_score=0.9,
        ),
        ExtractedFinding(
            claim="Hallucinated claim",
            evidence="quantum computing accelerates backpropagation by 1000x",
            source_ids=["REF_1", "REF_2"],
            confidence_score=0.1,
        ),
    ]

    verified, unverified = verify_evidence_in_documents(findings, documents)

    assert verified["finding_0"] is True
    assert verified["finding_1"] is False
    assert "Hallucinated claim" in unverified


@pytest.mark.asyncio
async def test_check_single_link_head_success():
    with respx.mock(base_url="https://example.com") as mock:
        mock.head("/paper").respond(status_code=200)

        async with httpx.AsyncClient() as client:
            is_alive = await check_single_link("https://example.com/paper", client=client)
            assert is_alive is True


@pytest.mark.asyncio
async def test_check_single_link_fallback_to_get_on_405():
    with respx.mock(base_url="https://example.com") as mock:
        mock.head("/no-head").respond(status_code=405)
        mock.get("/no-head").respond(status_code=200, text="content")

        async with httpx.AsyncClient() as client:
            is_alive = await check_single_link("https://example.com/no-head", client=client)
            assert is_alive is True
