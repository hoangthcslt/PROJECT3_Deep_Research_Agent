"""
Node 3: Document Reader & Ingest
Reads full content from web URLs and uploaded PDFs,
sanitizes external text, chunks and stores embeddings in Qdrant.

Spec compliance:
- docs/spec/00_overview.md
- docs/spec/01_use_cases.md (UC-05)
- docs/plan.md (W4-1, W4-2)
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.config import settings
from app.graph.state import DeepResearchState
from app.guardrails.content_safety import sanitize_external_data
from app.models.schemas import SourceMetadata
from app.services.qdrant_service import QdrantService
from app.services.qdrant_service import qdrant_service as default_qdrant_service
from app.tools.parse_pdf import parse_pdf as default_parse_pdf
from app.tools.read_url import read_url as default_read_url

logger = logging.getLogger(__name__)


async def reader_node(
    state: DeepResearchState,
    *,
    read_url_fn: Callable[..., Any] | None = None,
    parse_pdf_fn: Callable[..., Any] | None = None,
    qdrant: QdrantService | None = None,
) -> dict[str, Any]:
    """
    Read full content from approved sources and uploaded PDFs,
    sanitize against prompt injection, then embed and index into Qdrant.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    logger.info("📖 Reader: Starting document ingestion...")

    session_id = state.get("session_id", "default_session")
    all_sources = list(state.get("sources") or state.get("sources_found") or [])
    approved_ids = set(state.get("approved_source_ids") or [s.source_id for s in all_sources])
    uploaded_files = state.get("user_uploaded_files", [])

    url_reader = read_url_fn or default_read_url
    pdf_parser = parse_pdf_fn or default_parse_pdf
    vector_db = qdrant or default_qdrant_service

    # Filter to approved sources
    sources_to_read = [s for s in all_sources if s.source_id in approved_ids]

    documents_read: list[dict[str, Any]] = []
    uploaded_sources: list[SourceMetadata] = []
    errors: list[str] = []
    docs_processed = 0

    # ── Read web / paper sources ──
    for source in sources_to_read:
        if docs_processed >= settings.max_documents_to_read:
            logger.info("Soft cap reached for max documents to read; skipping further downloads")
            break

        if source.url:
            try:
                result = await url_reader(source.url)
                if result.full_text:
                    sanitized_text = sanitize_external_data(result.full_text)
                    doc_entry = {
                        "source_id": source.source_id,
                        "title": result.title or source.title,
                        "content": sanitized_text,
                        "url": source.url,
                        "source_type": source.source_type,
                    }
                    documents_read.append(doc_entry)
                    docs_processed += 1

                    await vector_db.ingest_document(
                        session_id=session_id,
                        source_id=source.source_id,
                        content=sanitized_text,
                        metadata={
                            "source_url": source.url,
                            "source_type": source.source_type,
                            "title": result.title or source.title,
                        },
                    )
                    logger.info(f"📖 Reader: Ingested '{result.title}' ({source.source_id})")
                else:
                    logger.warning(f"⚠️ Reader: Empty content from {source.url}")

            except Exception as exc:
                err_msg = f"Failed to read source {source.source_id} ({source.url}): {str(exc)}"
                logger.error(f"❌ {err_msg}")
                errors.append(err_msg)

    # ── Read user-uploaded PDFs ──
    for idx, file_path in enumerate(uploaded_files, start=1):
        if docs_processed >= settings.max_documents_to_read:
            break

        try:
            pdf_res = pdf_parser(file_path)
            if pdf_res.full_text:
                pdf_source_id = f"REF_PDF_{idx}"
                sanitized_text = sanitize_external_data(pdf_res.full_text)
                title = pdf_res.metadata.get("title") or Path(file_path).name

                doc_entry = {
                    "source_id": pdf_source_id,
                    "title": title,
                    "content": sanitized_text,
                    "file_path": file_path,
                    "source_type": "uploaded_pdf",
                    "page_count": pdf_res.page_count,
                }
                documents_read.append(doc_entry)
                uploaded_sources.append(
                    SourceMetadata(
                        source_id=pdf_source_id,
                        title=str(title),
                        source_type="uploaded_pdf",
                        tier=1,
                        credibility_tier=1,
                        content_snippet=sanitized_text[:240],
                        approved=True,
                    )
                )
                docs_processed += 1

                await vector_db.ingest_document(
                    session_id=session_id,
                    source_id=pdf_source_id,
                    content=sanitized_text,
                    metadata={
                        "source_type": "uploaded_pdf",
                        "title": title,
                        "page_count": pdf_res.page_count,
                    },
                )
                logger.info(f"📖 Reader: Ingested uploaded PDF '{file_path}' ({pdf_res.page_count} pages)")

        except Exception as exc:
            err_msg = f"Failed to parse PDF {file_path}: {str(exc)}"
            logger.error(f"❌ {err_msg}")
            errors.append(err_msg)

    logger.info(f"📖 Reader: Successfully ingested {len(documents_read)} documents into Qdrant")

    return {
        "sources": uploaded_sources,
        "sources_found": uploaded_sources,
        "documents": documents_read,
        "documents_read": documents_read,
        "status": "EXTRACTING",
        "errors": errors,
    }
