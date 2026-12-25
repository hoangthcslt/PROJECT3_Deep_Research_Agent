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
    _LINK_CHECK_CACHE,
    audit_report_citations,
    check_single_link,
    extract_inline_citations,
    prune_uncited_claim_sentences,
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


@pytest.mark.asyncio
async def test_check_single_link_accepts_anti_bot_429_and_503_but_rejects_404():
    """Anti-bot / rate-limit responses (e.g. Medium 429, Cloudflare 503) must not strip valid citations."""
    _LINK_CHECK_CACHE.clear()
    with respx.mock(base_url="https://medium.com") as mock:
        mock.head("/article-429").respond(status_code=429)
        mock.get("/article-429").respond(status_code=429)
        mock.head("/cloudflare-503").respond(status_code=503)
        mock.get("/cloudflare-503").respond(status_code=503)
        mock.head("/missing-404").respond(status_code=404)
        mock.get("/missing-404").respond(status_code=404)

        async with httpx.AsyncClient() as client:
            assert await check_single_link("https://medium.com/article-429", client=client) is True
            assert await check_single_link("https://medium.com/cloudflare-503", client=client) is True
            assert await check_single_link("https://medium.com/missing-404", client=client) is False


def test_prune_uncited_preserves_decimals_domains_and_adjacent_sentences():
    """Pruning an uncited sentence with decimals/domains/abbreviations must remove the whole sentence cleanly without clipping."""
    report = (
        "## 1. Executive Summary\n\n"
        "This uncited claim from medium.com (e.g., CrewAI v0.28) achieves 98.5% accuracy with 0.25 latency out of 1.00 on internal benchmarks. "
        "Verified roles and tasks are coordinated by CrewAI [^REF_1].\n"
    )
    sources = [
        SourceMetadata(
            source_id="REF_1",
            title="CrewAI Guide",
            url="https://medium.com/crewai",
            source_type="webpage",
        )
    ]

    audit = audit_report_citations(report, sources, check_uncited=True)
    assert len(audit.uncited_claim_sentences) == 1

    pruned = prune_uncited_claim_sentences(audit.sanitized_report, audit.uncited_claim_sentences)
    # Entire uncited sentence removed — zero dangling numeric/domain fragments left behind
    assert "98.5%" not in pruned
    assert "0.25" not in pruned
    assert "1.00" not in pruned
    assert "medium.com" not in pruned
    # Adjacent cited sentence remains completely intact
    assert "Verified roles and tasks are coordinated by CrewAI [^REF_1]." in pruned


def test_audit_does_not_flag_low_coverage_abstention_meta_sentences():
    """Honest coverage-score / zero-evidence abstention framing must not be falsely pruned."""
    report = (
        "## 1. Executive Summary\n\n"
        "The coverage score is 0.25 out of 1.00, and the source provides no benchmark figures or empirical deployment results, "
        "so there is no basis for concluding that CrewAI outperforms other frameworks. "
        "CrewAI coordinates role-based agents with memory and tools [^REF_1].\n"
    )
    sources = [
        SourceMetadata(
            source_id="REF_1",
            title="CrewAI Guide",
            url="https://medium.com/crewai",
            source_type="webpage",
        )
    ]

    audit = audit_report_citations(report, sources, check_uncited=True)
    assert audit.uncited_claim_sentences == []
    assert audit.valid_citations_count == 1


def test_link_check_cache_bounds_size_and_expires_ttl(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.guardrails.citation_guard as cg_mod

    _LINK_CHECK_CACHE.clear()
    monkeypatch.setattr(cg_mod, "_LINK_CHECK_CACHE_MAX_SIZE", 3)
    monkeypatch.setattr(cg_mod, "_LINK_CHECK_CACHE_TTL_SECONDS", 10.0)

    now = [100.0]
    monkeypatch.setattr(cg_mod.time, "monotonic", lambda: now[0])

    cg_mod._set_cached_link("https://a.example", True)
    cg_mod._set_cached_link("https://b.example", True)
    cg_mod._set_cached_link("https://c.example", False)
    # Touch a so b becomes least recently used
    assert cg_mod._get_cached_link("https://a.example") is True
    cg_mod._set_cached_link("https://d.example", True)

    assert len(_LINK_CHECK_CACHE) == 3
    assert "https://b.example" not in _LINK_CHECK_CACHE
    assert cg_mod._get_cached_link("https://a.example") is True

    # Advance past TTL -> entries expire lazily
    now[0] = 115.0
    assert cg_mod._get_cached_link("https://a.example") is None
    assert "https://a.example" not in _LINK_CHECK_CACHE
    _LINK_CHECK_CACHE.clear()
