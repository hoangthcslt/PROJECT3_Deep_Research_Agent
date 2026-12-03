"""
Citation Guardrail — strictly enforces "No Citation, No Claim".
Verifies that all inline citations [^REF_X] map to known sources,
evidence substrings exist in source documents, and external links/DOIs are accessible.

Spec compliance:
- docs/spec/00_overview.md (Nguyên tắc No Citation, No Claim, link check HEAD+GET)
- docs/spec/01_use_cases.md (UC-07, UC-14)
- docs/plan.md (W4-5)
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from app.models.schemas import ExtractedFinding, SourceMetadata

logger = logging.getLogger(__name__)

# In-memory cache for link checks within session/process
_LINK_CHECK_CACHE: dict[str, bool] = {}


class CitationAuditResult(BaseModel):
    """Detailed audit result produced by Citation Guard."""
    total_citations: int = 0
    valid_citations_count: int = 0
    hallucinated_source_ids: list[str] = Field(default_factory=list)
    uncited_claim_sentences: list[str] = Field(default_factory=list)
    unverified_evidence_findings: list[str] = Field(default_factory=list)
    link_status: dict[str, bool] = Field(default_factory=dict)
    is_valid: bool = True
    sanitized_report: str = ""
    rejection_reasons: list[str] = Field(default_factory=list)


def extract_inline_citations(text: str) -> set[str]:
    """Extract all citation tags of the form [^REF_1], [^REF_PDF_2], etc."""
    return set(re.findall(r"\[\^(REF_[\w\-]+)\]", text))


def split_into_sentences(text: str) -> list[str]:
    """Split text into sentences while respecting common abbreviations."""
    # Remove markdown headers and list bullets at start of lines for sentence extraction
    cleaned_lines = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#") or stripped.startswith("```") or stripped.startswith("|"):
            continue
        cleaned_lines.append(stripped)

    block = " ".join(cleaned_lines)
    # Split by period, question mark, exclamation mark followed by space
    raw_sentences = re.split(r"(?<=[.?!])\s+", block)
    return [s.strip() for s in raw_sentences if len(s.strip()) > 15]


def verify_evidence_in_documents(
    findings: list[ExtractedFinding],
    documents: list[dict[str, Any]],
) -> tuple[dict[str, bool], list[str]]:
    """
    Verify that each finding's evidence substring exists in at least one
    of its cited source documents.
    """
    doc_text_by_id: dict[str, str] = {}
    for doc in documents:
        sid = doc.get("source_id")
        content = doc.get("content") or doc.get("full_text") or ""
        if sid and content:
            doc_text_by_id[sid] = doc_text_by_id.get(sid, "") + "\n" + content

    verified: dict[str, bool] = {}
    unverified_claims: list[str] = []

    for idx, finding in enumerate(findings):
        evidence_clean = re.sub(r"\s+", " ", finding.evidence.strip().lower())
        if not evidence_clean:
            verified[f"finding_{idx}"] = False
            unverified_claims.append(finding.claim)
            continue

        found = False
        for sid in finding.source_ids:
            doc_content = doc_text_by_id.get(sid, "")
            doc_content_clean = re.sub(r"\s+", " ", doc_content.lower())
            if evidence_clean in doc_content_clean:
                found = True
                break
            # Fuzzy match: first 40 chars of evidence
            if len(evidence_clean) > 40 and evidence_clean[:40] in doc_content_clean:
                found = True
                break

        verified[f"finding_{idx}"] = found
        if not found:
            unverified_claims.append(finding.claim)

    return verified, unverified_claims


async def check_single_link(
    url: str,
    client: httpx.AsyncClient | None = None,
    timeout_seconds: float = 4.0,
) -> bool:
    """
    Check if a URL or DOI is live.
    Strategy:
    1. Check memory cache.
    2. Try HEAD request with redirects.
    3. If HEAD fails or gives 403/404/405/429/method not allowed, fallback to GET (stream 1st chunk).
    4. Accept 2xx and 3xx.
    """
    if not url or not url.startswith("http"):
        return False

    if url in _LINK_CHECK_CACHE:
        return _LINK_CHECK_CACHE[url]

    # Quick domain check: skip known academic paywalls that block automated scrapers but are valid
    parsed = urlparse(url)
    hostname = parsed.hostname or ""
    if any(valid_domain in hostname for valid_domain in ["doi.org", "arxiv.org", "semanticscholar.org", "github.com"]):
        # Still attempt HEAD, but handle paywall blocks gracefully
        pass

    close_client = False
    if client is None:
        client = httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout_seconds,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MowsisCitationGuard/1.0"},
        )
        close_client = True

    try:
        try:
            head_resp = await client.head(url)
            if 200 <= head_resp.status_code < 400:
                _LINK_CHECK_CACHE[url] = True
                return True
        except (httpx.RequestError, httpx.HTTPStatusError):
            pass

        # Fallback to streaming GET
        try:
            async with client.stream("GET", url) as get_resp:
                is_ok = 200 <= get_resp.status_code < 400 or get_resp.status_code == 403
                # 403 often means bot challenged (Cloudflare), but host exists and responded
                _LINK_CHECK_CACHE[url] = is_ok
                return is_ok
        except (httpx.RequestError, httpx.HTTPStatusError):
            _LINK_CHECK_CACHE[url] = False
            return False

    finally:
        if close_client:
            await client.aclose()


async def verify_all_source_links(
    sources: list[SourceMetadata],
    timeout_seconds: float = 4.0,
) -> dict[str, bool]:
    """Verify accessibility of all source URLs and DOIs."""
    results: dict[str, bool] = {}
    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=timeout_seconds,
        headers={"User-Agent": "MowsisCitationGuard/1.0"},
    ) as client:
        for src in sources:
            # Uploaded PDFs have local paths, always considered valid
            if src.source_type == "uploaded_pdf":
                results[src.source_id] = True
                continue

            target_url = src.url
            if src.doi and not target_url:
                target_url = f"https://doi.org/{src.doi.removeprefix('https://doi.org/')}"

            if not target_url:
                results[src.source_id] = False
                continue

            results[src.source_id] = await check_single_link(target_url, client=client, timeout_seconds=timeout_seconds)

    return results


def prune_uncited_claim_sentences(
    report_markdown: str,
    uncited_sentences: list[str],
) -> str:
    """
    Deterministically remove uncited factual claim sentences from a report
    when guardrail repair cannot ground them (Rule 1: No Citation, No Claim).
    """
    if not report_markdown or not uncited_sentences:
        return report_markdown

    cleaned = report_markdown
    for snippet in uncited_sentences:
        if not snippet:
            continue
        # Remove only the flagged sentence without crossing prior sentence boundaries
        escaped_prefix = re.escape(snippet[:80])
        cleaned = re.sub(
            rf"[^.!?\n]*{escaped_prefix}[^.!?\n]*[.!?]?",
            "",
            cleaned,
        )

    # Collapse extra blank lines / double spaces introduced by sentence removal
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def strip_dead_link_citations(
    report_markdown: str,
    dead_source_ids: list[str],
) -> str:
    """Remove inline citation tags referencing sources whose URLs/DOIs failed verification."""
    if not report_markdown or not dead_source_ids:
        return report_markdown

    sanitized = report_markdown
    for sid in dead_source_ids:
        sanitized = re.sub(rf"\[\^{re.escape(sid)}\]", "", sanitized)
    return re.sub(r"[ \t]{2,}", " ", sanitized)


def audit_report_citations(
    report_markdown: str,
    sources: list[SourceMetadata],
    check_uncited: bool = True,
) -> CitationAuditResult:
    """
    Audit report text against known sources:
    - Finds all [^REF_X] tags.
    - Checks for hallucinated reference IDs.
    - Flags sentences with factual claims lacking citations.
    - Generates sanitized report by removing hallucinated citations.
    """
    result = CitationAuditResult()
    if not report_markdown:
        result.is_valid = True
        result.sanitized_report = ""
        return result

    known_source_ids = {s.source_id for s in sources}
    all_citations = extract_inline_citations(report_markdown)
    result.total_citations = len(all_citations)

    # Detect hallucinated references
    hallucinated = sorted(list(all_citations - known_source_ids))
    result.hallucinated_source_ids = hallucinated
    result.valid_citations_count = len(all_citations - set(hallucinated))

    sanitized = report_markdown
    # Remove hallucinated citation tags from text
    for fake_ref in hallucinated:
        sanitized = re.sub(rf"\[\^{re.escape(fake_ref)}\]", "", sanitized)
        result.rejection_reasons.append(f"Removed hallucinated reference [^{fake_ref}]")

    # Clean double spaces caused by removed tags
    sanitized = re.sub(r" +", " ", sanitized)

    # Detect uncited factual sentences
    if check_uncited:
        sentences = split_into_sentences(sanitized)
        factual_indicators = [
            "achieves", "outperforms", "improves", "surpasses", "benchmark", "accuracy",
            "percent", "%", "latency", "dataset", "proposed", "introduced",
            "đạt được", "vượt trội", "kết quả", "chính xác", "nghiên cứu", "thử nghiệm",
        ]
        for sent in sentences:
            has_citation = bool(re.search(r"\[\^REF_[\w\-]+\]", sent))
            has_factual_marker = any(k in sent.lower() for k in factual_indicators)
            if has_factual_marker and not has_citation:
                result.uncited_claim_sentences.append(sent[:120])

    if hallucinated:
        result.is_valid = False
    else:
        result.is_valid = True

    result.sanitized_report = sanitized
    return result
