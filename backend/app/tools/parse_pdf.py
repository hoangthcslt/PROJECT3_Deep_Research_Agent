"""
Tool: parse_pdf — PyMuPDF4LLM PDF parser (W3-4).

Extracts text, tables, and metadata from uploaded PDF files into LLM-ready Markdown:
- Preserves Markdown table structures (| col1 | col2 |)
- Scanned PDF detection: detects and warns when a PDF lacks an OCR text layer
- Extracts document metadata (page count, title, author)
- Graceful error handling for corrupted files
"""

from __future__ import annotations

import logging
from pathlib import Path

import pymupdf
import pymupdf4llm

from app.models.schemas import PDFParseResult

logger = logging.getLogger(__name__)

# Minimum average characters per page to consider a document text-searchable
_MIN_CHARS_PER_PAGE = 50


def parse_pdf(file_path: str | Path) -> PDFParseResult:
    """
    Parse a PDF file into clean Markdown with table preservation.
    Warns if the document appears to be scanned without an OCR text layer.

    Args:
        file_path: Path to the PDF file on disk.

    Returns:
        PDFParseResult with markdown text, page count, table count, and scan warning.
    """
    path_str = str(file_path)
    path_obj = Path(file_path)

    if not path_obj.exists():
        logger.error("PDF file not found: %s", path_str)
        return PDFParseResult(
            file_path=path_str,
            page_count=0,
            metadata={"error": "File not found"},
            tables_detected=0,
            is_scanned=False,
            warning="File not found",
            full_text="",
        )

    try:
        doc = pymupdf.open(path_str)
        page_count = doc.page_count
        metadata = dict(doc.metadata) if doc.metadata else {}
        doc.close()

        # Convert to LLM-ready markdown using pymupdf4llm
        md_text = pymupdf4llm.to_markdown(path_str)

        # Count tables (markdown table delimiter lines: |---| or |:---|)
        tables_count = md_text.count("|---|") + md_text.count("|:---|") + md_text.count("| --- |")

        # Scanned PDF detection
        is_scanned = False
        warning = None
        total_chars = len(md_text.strip())
        avg_chars = total_chars / max(1, page_count)

        if page_count > 0 and avg_chars < _MIN_CHARS_PER_PAGE:
            is_scanned = True
            warning = (
                "Cảnh báo: Tệp PDF có dấu hiệu là bản scan thiếu text layer (OCR). "
                "Nội dung trích xuất có thể bị thiếu hoặc rỗng."
            )
            logger.warning("Scanned PDF detected for %s (avg %0.1f chars/page)", path_str, avg_chars)

        logger.info(
            "parse_pdf('%s') -> %d pages, %d chars, %d tables (scanned=%s)",
            path_str,
            page_count,
            total_chars,
            tables_count,
            is_scanned,
        )

        return PDFParseResult(
            file_path=path_str,
            page_count=page_count,
            metadata=metadata,
            tables_detected=tables_count,
            is_scanned=is_scanned,
            warning=warning,
            full_text=md_text,
        )

    except Exception as exc:
        logger.error("PDF parsing failed for %s: %s", path_str, exc)
        return PDFParseResult(
            file_path=path_str,
            page_count=0,
            metadata={"error": str(exc)},
            tables_detected=0,
            is_scanned=False,
            warning=f"Parsing error: {exc}",
            full_text="",
        )
