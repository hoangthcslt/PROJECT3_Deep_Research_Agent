"""
Unit tests for read_url (SSRF guard, sanitization) and parse_pdf (table extraction, scanned detection) (W3-4).
Runs completely offline without external network.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from app.models.schemas import PDFParseResult, WebScrapeResult
from app.tools.parse_pdf import parse_pdf
from app.tools.read_url import SSRFProtectionError, read_url, sanitize_html, validate_url_safety

_FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"


# ── SSRF Protection Tests ──


@pytest.mark.parametrize(
    "prohibited_url",
    [
        "http://localhost:8000/secret",
        "http://127.0.0.1/admin",
        "http://[::1]/debug",
        "http://192.168.1.100/router",
        "http://10.0.0.5/internal",
        "http://172.16.0.2/database",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
    ],
)
def test_validate_url_safety_blocks_internal_and_private_ips(prohibited_url: str) -> None:
    with pytest.raises((SSRFProtectionError, ValueError)):
        validate_url_safety(prohibited_url)


def test_validate_url_safety_blocks_invalid_schemes() -> None:
    for bad_scheme in ("file:///etc/passwd", "ftp://internal.repo", "gopher://bad"):
        with pytest.raises(ValueError, match="scheme"):
            validate_url_safety(bad_scheme)


def test_validate_url_safety_allows_public_urls() -> None:
    # Public domain names
    validate_url_safety("https://arxiv.org/abs/1706.03762")
    validate_url_safety("https://en.wikipedia.org/wiki/Transformer_(deep_learning)")


async def test_read_url_blocks_ssrf_without_network() -> None:
    res = await read_url("http://127.0.0.1:9000/metrics")
    assert isinstance(res, WebScrapeResult)
    assert "SSRF" in res.title
    assert res.full_text == ""


def test_sanitize_html_strips_scripts_and_styles() -> None:
    raw_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Paper Title: Direct Preference Optimization</title>
        <style>body { background: black; }</style>
        <script>alert('malicious script');</script>
    </head>
    <body>
        <nav><a href="/home">Home</a></nav>
        <h1>Direct Preference Optimization</h1>
        <p>DPO is an algorithm for aligning LLMs without reinforcement learning.</p>
        <footer>Copyright 2024</footer>
    </body>
    </html>
    """
    title, clean_text = sanitize_html(raw_html)
    assert title == "Paper Title: Direct Preference Optimization"
    assert "Direct Preference Optimization" in clean_text
    assert "DPO is an algorithm" in clean_text
    # Script, style, nav, and footer must be decomposed
    assert "alert" not in clean_text
    assert "background: black" not in clean_text
    assert "Copyright" not in clean_text
    assert "Home" not in clean_text


@respx.mock
async def test_read_url_clean_extraction() -> None:
    target_url = "https://example.com/research-paper"
    html_content = """
    <html>
    <head><title>Research Overview</title></head>
    <body>
        <p>First paragraph of scientific evidence.</p>
    </body>
    </html>
    """
    respx.get(target_url).mock(
        return_value=httpx.Response(
            200,
            text=html_content,
            headers={"Content-Type": "text/html; charset=utf-8"},
        )
    )

    result = await read_url(target_url)
    assert result.title == "Research Overview"
    assert "First paragraph of scientific evidence." in result.full_text


# ── PDF Parsing Tests ──


def test_parse_pdf_with_table() -> None:
    table_pdf = _FIXTURES_DIR / "sample_table.pdf"
    assert table_pdf.exists(), "sample_table.pdf fixture missing"

    result = parse_pdf(table_pdf)
    assert isinstance(result, PDFParseResult)
    assert result.page_count == 1
    assert "Research Benchmark Report" in result.full_text
    assert "LangGraph" in result.full_text
    assert "CrewAI" in result.full_text
    assert result.is_scanned is False
    assert result.warning is None


def test_parse_pdf_detects_scanned_pdf_warning() -> None:
    scanned_pdf = _FIXTURES_DIR / "sample_scanned.pdf"
    assert scanned_pdf.exists(), "sample_scanned.pdf fixture missing"

    result = parse_pdf(scanned_pdf)
    assert isinstance(result, PDFParseResult)
    assert result.page_count == 1
    assert result.is_scanned is True
    assert result.warning is not None
    assert "scan" in result.warning.lower()


def test_parse_pdf_non_existent_file() -> None:
    result = parse_pdf("non_existent_path_file.pdf")
    assert result.page_count == 0
    assert result.warning == "File not found"
    assert result.full_text == ""
