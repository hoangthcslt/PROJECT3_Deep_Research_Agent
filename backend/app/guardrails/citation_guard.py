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
import time
from collections import OrderedDict
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.models.schemas import ExtractedFinding, SourceMetadata

logger = logging.getLogger(__name__)

# Bounded LRU + TTL cache for link checks within process (prevents unbounded RAM growth)
_LINK_CHECK_CACHE_MAX_SIZE = 1024
_LINK_CHECK_CACHE_TTL_SECONDS = 3600.0
_LINK_CHECK_CACHE: OrderedDict[str, tuple[bool, float]] = OrderedDict()


def _get_cached_link(url: str) -> bool | None:
    entry = _LINK_CHECK_CACHE.get(url)
    if entry is None:
        return None
    is_ok, cached_at = entry
    if time.monotonic() - cached_at > _LINK_CHECK_CACHE_TTL_SECONDS:
        _LINK_CHECK_CACHE.pop(url, None)
        return None
    _LINK_CHECK_CACHE.move_to_end(url)
    return is_ok


def _set_cached_link(url: str, is_ok: bool) -> None:
    now = time.monotonic()
    _LINK_CHECK_CACHE[url] = (is_ok, now)
    _LINK_CHECK_CACHE.move_to_end(url)
    while len(_LINK_CHECK_CACHE) > _LINK_CHECK_CACHE_MAX_SIZE:
        _LINK_CHECK_CACHE.popitem(last=False)

# Realistic browser headers prevent false-positive dead-link blocks on anti-bot hosts (e.g., Medium, IEEE, Cloudflare)
_BROWSER_LINK_CHECK_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,vi;q=0.8",
}

# HTTP responses indicating the host is alive but gating automated requests (paywall, Cloudflare, rate limit)
_ALIVE_OR_BOT_GATED_STATUSES: frozenset[int] = frozenset({401, 403, 406, 429, 503})

# Common abbreviations whose trailing period must NOT trigger a sentence split
_ABBREV_RE = re.compile(
    r"(?:\b(?:e\.g|i\.e|et\s+al|vs|dr|prof|mr|ms|mrs|fig|eq|sec|no|vol|pp|st|approx|etc|vd|tp)\.)",
    re.IGNORECASE,
)

# Transparent coverage / zero-evidence abstention meta-statements instructed by synthesizer_v2
_ABSTENTION_META_PATTERNS: tuple[str, ...] = (
    "coverage score",
    "độ phủ",
    "reflector",
    "no benchmark",
    "no empirical",
    "no basis for concluding",
    "provides no ",
    "does not provide ",
    "offers only ",
    "cannot be treated as cross-validated",
    "chưa có dữ liệu",
    "chưa có công trình",
    "không có dữ liệu",
    "không cung cấp",
    "chưa tìm thấy",
)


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


def _split_line_into_sentences(line: str) -> list[str]:
    """
    Split a single Markdown prose line into complete sentences without breaking on
    decimal numbers (`0.25`, `1.00`), domains (`medium.com`), or common abbreviations (`e.g.`, `et al.`).
    """
    text = line.strip()
    if not text:
        return []

    sentences: list[str] = []
    start = 0
    for match in re.finditer(r"([.!?])(?:\s+|$)", text):
        end_idx = match.end(1)
        candidate = text[start:end_idx]

        # Do not split inside common abbreviations such as `e.g.`, `et al.`, `Fig.`
        if match.group(1) == "." and _ABBREV_RE.search(candidate):
            # Check if the abbreviation is right at the end of `candidate`
            abbrev_match = list(_ABBREV_RE.finditer(candidate))
            if abbrev_match and abbrev_match[-1].end() == len(candidate):
                continue

        sent = candidate.strip()
        if sent:
            sentences.append(sent)
        start = match.end()

    tail = text[start:].strip()
    if tail:
        sentences.append(tail)

    return sentences


def split_into_sentences(text: str) -> list[str]:
    """Split text into sentences while respecting decimals, domains, and common abbreviations."""
    sentences: list[str] = []
    in_code_block = False
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block or not stripped:
            continue
        if stripped.startswith("#") or stripped.startswith("|"):
            continue
        for sent in _split_line_into_sentences(stripped):
            if len(sent) > 15:
                sentences.append(sent)
    return sentences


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
    timeout_seconds: float = 6.0,
) -> bool:
    """
    Check if a URL or DOI is live.
    Strategy:
    1. Check memory cache.
    2. Try HEAD request with redirects.
    3. If HEAD fails or returns non-2xx/3xx, fallback to GET (stream 1st chunk).
    4. Accept 2xx, 3xx, and bot/paywall/rate-limit gates (401, 403, 406, 429, 503) as reachable hosts.
    """
    if not url or not url.startswith("http"):
        return False

    cached = _get_cached_link(url)
    if cached is not None:
        return cached

    close_client = False
    if client is None:
        client = httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout_seconds,
            headers=_BROWSER_LINK_CHECK_HEADERS,
        )
        close_client = True

    try:
        try:
            head_resp = await client.head(url)
            if 200 <= head_resp.status_code < 400:
                _set_cached_link(url, True)
                return True
        except (httpx.RequestError, httpx.HTTPStatusError):
            pass

        # Fallback to streaming GET
        try:
            async with client.stream("GET", url) as get_resp:
                is_ok = (
                    200 <= get_resp.status_code < 400
                    or get_resp.status_code in _ALIVE_OR_BOT_GATED_STATUSES
                )
                _set_cached_link(url, is_ok)
                return is_ok
        except (httpx.RequestError, httpx.HTTPStatusError):
            _set_cached_link(url, False)
            return False

    finally:
        if close_client:
            await client.aclose()


async def verify_all_source_links(
    sources: list[SourceMetadata],
    timeout_seconds: float = 6.0,
) -> dict[str, bool]:
    """Verify accessibility of all source URLs and DOIs."""
    results: dict[str, bool] = {}
    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=timeout_seconds,
        headers=_BROWSER_LINK_CHECK_HEADERS,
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


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def prune_uncited_claim_sentences(
    report_markdown: str,
    uncited_sentences: list[str],
) -> str:
    """
    Deterministically remove full uncited factual claim sentences from a report
    when guardrail repair cannot ground them (Rule 1: No Citation, No Claim).

    Uses full-sentence boundary splitting per Markdown line so decimals (`0.25`, `1.00`),
    domains (`medium.com`), and abbreviations (`e.g.`, `et al.`) never cause a sentence
    to be clipped mid-way.
    """
    if not report_markdown or not uncited_sentences:
        return report_markdown

    targets = [_normalize_ws(s)[:120] for s in uncited_sentences if s and s.strip()]
    if not targets:
        return report_markdown

    def _matches_target(sentence: str) -> bool:
        norm = _normalize_ws(sentence)
        if not norm:
            return False
        for t in targets:
            if not t:
                continue
            prefix = t[:80]
            if norm.startswith(prefix) or prefix in norm:
                return True
        return False

    out_lines: list[str] = []
    in_code_block = False

    for line in report_markdown.split("\n"):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            out_lines.append(line)
            continue
        if in_code_block or not stripped or stripped.startswith("#") or stripped.startswith("|"):
            out_lines.append(line)
            continue

        # Preserve leading Markdown list bullet or blockquote prefix if any
        prefix_match = re.match(r"^(\s*(?:[-*+]|\d+\.|>)\s+)(.*)$", line)
        line_prefix = prefix_match.group(1) if prefix_match else ""
        body_text = prefix_match.group(2) if prefix_match else line

        sentences = _split_line_into_sentences(body_text)
        if not sentences:
            out_lines.append(line)
            continue

        kept = [s for s in sentences if not _matches_target(s)]
        if len(kept) == len(sentences):
            out_lines.append(line)
        elif kept:
            out_lines.append(f"{line_prefix}{' '.join(kept)}")
        # If every sentence on the line was pruned, omit the line cleanly

    cleaned = "\n".join(out_lines)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def strip_dead_link_citations_with_stats(
    report_markdown: str,
    dead_source_ids: list[str],
) -> tuple[str, int]:
    """
    Remove inline citation tags referencing sources whose URLs/DOIs failed verification.

    Rule 1 (No Citation, No Claim):
    - If a prose/list/blockquote sentence still retains at least one live `[^REF_Y]` citation
      after removing dead tags, keep the sentence with only the dead tag(s) removed.
    - If removing dead tag(s) leaves a sentence with ZERO citations, prune that entire
      sentence cleanly and count it in `pruned_sentences_count`.
    - Markdown headings, code blocks, Section 5 (rebuilt deterministically), and table
      column structures are preserved safely (dead tags inside table rows are stripped
      without dropping table columns).
    """
    if not report_markdown or not dead_source_ids:
        return report_markdown, 0

    dead_set = set(dead_source_ids)
    dead_pattern = re.compile(
        r"\[\^(" + "|".join(re.escape(sid) for sid in sorted(dead_set)) + r")\]"
    )
    any_cite_pattern = re.compile(r"\[\^REF_[\w\-]+\]")

    out_lines: list[str] = []
    in_code_block = False
    in_references_section = False
    pruned_count = 0

    for line in report_markdown.split("\n"):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            out_lines.append(line)
            continue
        if in_code_block:
            out_lines.append(line)
            continue
        if stripped.startswith("## "):
            in_references_section = bool(
                re.match(r"^##\s*(?:5\b|tài liệu tham khảo|references|bibliography)", stripped, re.IGNORECASE)
            )
            out_lines.append(line)
            continue
        if in_references_section or not stripped or stripped.startswith("#"):
            out_lines.append(line)
            continue
        if stripped.startswith("|"):
            # Preserve Markdown table geometry; only strip dead inline tags inside cells
            out_lines.append(re.sub(r"[ \t]{2,}", " ", dead_pattern.sub("", line)))
            continue
        if not dead_pattern.search(line):
            out_lines.append(line)
            continue

        prefix_match = re.match(r"^(\s*(?:[-*+]|\d+\.|>)\s+)(.*)$", line)
        line_prefix = prefix_match.group(1) if prefix_match else ""
        body_text = prefix_match.group(2) if prefix_match else line

        sentences = _split_line_into_sentences(body_text)
        if not sentences:
            cleaned_line = re.sub(r"[ \t]{2,}", " ", dead_pattern.sub("", line)).strip()
            out_lines.append(cleaned_line)
            continue

        kept: list[str] = []
        for sent in sentences:
            if not dead_pattern.search(sent):
                kept.append(sent)
                continue
            stripped_sent = re.sub(r"[ \t]{2,}", " ", dead_pattern.sub("", sent))
            stripped_sent = re.sub(r"\s+([.,;:!?])", r"\1", stripped_sent).strip()
            if any_cite_pattern.search(stripped_sent):
                kept.append(stripped_sent)
            else:
                pruned_count += 1

        if kept:
            out_lines.append(f"{line_prefix}{' '.join(kept)}")

    cleaned = "\n".join(out_lines)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip(), pruned_count


def strip_dead_link_citations(
    report_markdown: str,
    dead_source_ids: list[str],
) -> str:
    """Remove inline citation tags referencing dead sources and prune now-uncited sentences."""
    cleaned, _ = strip_dead_link_citations_with_stats(report_markdown, dead_source_ids)
    return cleaned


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
            lowered = sent.lower()
            has_factual_marker = any(k in lowered for k in factual_indicators)
            is_abstention_meta = any(p in lowered for p in _ABSTENTION_META_PATTERNS)
            if has_factual_marker and not has_citation and not is_abstention_meta:
                result.uncited_claim_sentences.append(sent[:160])

    if hallucinated:
        result.is_valid = False
    else:
        result.is_valid = True

    result.sanitized_report = sanitized
    return result
