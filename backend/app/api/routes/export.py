"""
Export API Routes — handles report export in Markdown (.md), PDF (.pdf), and BibTeX (.bib) (W5-4, UC-11).
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response

from app.services.export_service import (
    filter_citations_by_markdown,
    generate_bibtex,
    render_markdown_to_pdf_bytes,
)
from app.services.session_runner import SessionNotFoundError, session_runner

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/{session_id}/export")
async def export_report(
    session_id: str,
    format: str = Query(default="md", pattern="^(md|pdf|bib)$"),
    lang: str | None = Query(default=None, pattern="^(vi|en)$"),
) -> Response:
    """
    GET /api/v1/research/{session_id}/export?format=md|pdf|bib[&lang=vi|en]
    Export the research report or BibTeX references.
    """
    try:
        report_data = await session_runner.aget_report_data(session_id, lang=lang)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if report_data is None:
        raise HTTPException(status_code=404, detail="No report available for this session.")

    markdown_content: str = report_data["markdown_content"]
    citations: list[dict[str, object]] = report_data["citations"]
    short_id = session_id[:8]

    if format == "md":
        return PlainTextResponse(
            content=markdown_content,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="research_report_{short_id}.md"'
            },
        )

    if format == "bib":
        cited_only = filter_citations_by_markdown(citations, markdown_content)
        bib_content = generate_bibtex(cited_only)
        return PlainTextResponse(
            content=bib_content,
            media_type="application/x-bibtex; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="references_{short_id}.bib"'
            },
        )

    if format == "pdf":
        try:
            pdf_bytes = await asyncio.to_thread(render_markdown_to_pdf_bytes, markdown_content)
        except Exception as exc:
            logger.error("PDF export failed for session %s: %s", session_id, exc)
            raise HTTPException(
                status_code=500,
                detail="Failed to convert report to PDF; Markdown export remains available.",
            ) from exc

        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="research_report_{short_id}.pdf"'
            },
        )

    raise HTTPException(status_code=422, detail=f"Unsupported export format: {format}")
