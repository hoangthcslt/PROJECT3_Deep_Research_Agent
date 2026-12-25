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
import re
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

_PDF_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_PDF_DATE_PREFIX_RE = re.compile(r"D:((?:19|20)\d{2})")


def _extract_pdf_year(metadata: dict[str, Any] | None) -> int | None:
    """Best-effort publication/creation year extraction from PyMuPDF metadata."""
    if not metadata:
        return None
    raw_year = metadata.get("year")
    if isinstance(raw_year, int) and 1950 <= raw_year <= 2100:
        return raw_year
    if isinstance(raw_year, str) and raw_year.strip().isdigit():
        parsed = int(raw_year.strip())
        if 1950 <= parsed <= 2100:
            return parsed
    for key in ("creationDate", "modDate"):
        raw = metadata.get(key)
        if not isinstance(raw, str) or not raw:
            continue
        m = _PDF_DATE_PREFIX_RE.search(raw) or _PDF_YEAR_RE.search(raw)
        if m:
            parsed = int(m.group(1))
            if 1950 <= parsed <= 2100:
                return parsed
    return None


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
    uploaded_files = list(state.get("user_uploaded_files") or [])
    priority_urls = list(state.get("priority_urls") or [])

    existing_docs = list(state.get("documents") or state.get("documents_read") or [])
    already_read_ids = {str(d.get("source_id")) for d in existing_docs if d.get("source_id")}
    already_read_urls = {str(d.get("url")) for d in existing_docs if d.get("url")}
    already_read_paths = {str(d.get("file_path")) for d in existing_docs if d.get("file_path")}

    url_reader = read_url_fn or default_read_url
    pdf_parser = parse_pdf_fn or default_parse_pdf
    vector_db = qdrant or default_qdrant_service

    # Filter to approved sources not yet ingested in prior loops
    is_targeted = bool(state.get("targeted_re_search_active", False))
    targeted_new_set = set(state.get("targeted_new_source_ids") or [])
    latest_new_set = set(state.get("latest_new_source_ids") or [])
    if is_targeted and targeted_new_set:
        sources_to_read = [
            s
            for s in all_sources
            if s.source_id in targeted_new_set and s.source_id not in already_read_ids
        ]
    else:
        unread_approved = [
            s
            for s in all_sources
            if s.source_id in approved_ids and s.source_id not in already_read_ids
        ]
        if already_read_ids and latest_new_set:
            # On follow-up search loops, prioritize newly discovered sources before older unread backlog
            new_batch = [s for s in unread_approved if s.source_id in latest_new_set]
            backlog = [s for s in unread_approved if s.source_id not in latest_new_set]
            sources_to_read = [*new_batch, *backlog]
        else:
            sources_to_read = unread_approved

    documents_read: list[dict[str, Any]] = []
    extra_sources: list[SourceMetadata] = []
    errors: list[str] = []
    docs_processed = 0
    doc_read_cap = 3 if is_targeted else settings.max_documents_to_read

    def _usable_snippet(snippet: str | None) -> str:
        if not snippet:
            return ""
        cleaned = snippet.strip()
        if len(cleaned) < 20 or cleaned.lower() == "no abstract available":
            return ""
        return cleaned

    # ── 1. Read approved web / paper sources (with abstract fallback on paywall/403) ──
    for source in sources_to_read:
        if docs_processed >= doc_read_cap:
            logger.info("Soft cap (%d) reached for documents to read; skipping further downloads", doc_read_cap)
            break

        full_text = ""
        resolved_title = source.title
        used_fallback_abstract = False

        if source.url:
            try:
                result = await url_reader(source.url)
                if result.full_text:
                    full_text = result.full_text
                    resolved_title = result.title or source.title
                else:
                    logger.warning("⚠️ Reader: Empty content from %s (%s)", source.url, result.title)
            except Exception as exc:
                err_msg = f"Failed to read source {source.source_id} ({source.url}): {str(exc)}"
                logger.warning("⚠️ %s", err_msg)
                errors.append(err_msg)

        if not full_text:
            snippet = _usable_snippet(source.content_snippet)
            if snippet:
                full_text = f"Title: {source.title}\n\nAbstract / Summary:\n{snippet}"
                used_fallback_abstract = True
                logger.info(
                    "📖 Reader: Falling back to stored abstract/snippet for %s (%s)",
                    source.source_id,
                    source.title[:50],
                )

        if not full_text:
            continue

        try:
            sanitized_text = sanitize_external_data(full_text)
            doc_entry: dict[str, Any] = {
                "source_id": source.source_id,
                "title": resolved_title,
                "content": sanitized_text,
                "url": source.url,
                "source_type": source.source_type,
                "fallback_abstract": used_fallback_abstract,
            }
            documents_read.append(doc_entry)
            docs_processed += 1
            already_read_ids.add(source.source_id)
            if source.url:
                already_read_urls.add(source.url)

            await vector_db.ingest_document(
                session_id=session_id,
                source_id=source.source_id,
                content=sanitized_text,
                source_type=source.source_type,
                title=resolved_title,
                url=source.url,
                year=source.year,
                metadata={
                    "source_url": source.url,
                    "source_type": source.source_type,
                    "title": resolved_title,
                    "fallback_abstract": used_fallback_abstract,
                },
            )
            logger.info(f"📖 Reader: Ingested '{resolved_title}' ({source.source_id})")
        except Exception as exc:
            err_msg = f"Failed to ingest source {source.source_id}: {str(exc)}"
            logger.error(f"❌ {err_msg}")
            errors.append(err_msg)

    # ── 2. Read user-supplied priority URLs (SSRF-protected via read_url) ──
    existing_source_urls = {s.url for s in all_sources if s.url} | already_read_urls
    for idx, raw_url in enumerate(priority_urls, start=1):
        if docs_processed >= doc_read_cap:
            break

        cleaned_url = raw_url.strip()
        if not cleaned_url or cleaned_url in existing_source_urls:
            continue

        url_source_id = f"REF_URL_{idx}"
        if url_source_id in already_read_ids:
            continue

        try:
            result = await url_reader(cleaned_url)
            if result.full_text:
                sanitized_text = sanitize_external_data(result.full_text)
                title = result.title or cleaned_url
                doc_entry = {
                    "source_id": url_source_id,
                    "title": title,
                    "content": sanitized_text,
                    "url": cleaned_url,
                    "source_type": "webpage",
                }
                documents_read.append(doc_entry)
                extra_sources.append(
                    SourceMetadata(
                        source_id=url_source_id,
                        url=cleaned_url,
                        title=title,
                        source_type="webpage",
                        tier=2,
                        credibility_tier=2,
                        content_snippet=sanitized_text[:240],
                        approved=True,
                    )
                )
                docs_processed += 1
                existing_source_urls.add(cleaned_url)
                already_read_ids.add(url_source_id)

                await vector_db.ingest_document(
                    session_id=session_id,
                    source_id=url_source_id,
                    content=sanitized_text,
                    source_type="webpage",
                    title=title,
                    url=cleaned_url,
                    metadata={
                        "source_url": cleaned_url,
                        "source_type": "webpage",
                        "title": title,
                    },
                )
                logger.info(f"📖 Reader: Ingested priority URL '{cleaned_url}' ({url_source_id})")
        except Exception as exc:
            err_msg = f"Failed to read priority URL {cleaned_url}: {str(exc)}"
            logger.error(f"❌ {err_msg}")
            errors.append(err_msg)

    # ── 3. Read user-uploaded PDFs (always prioritized over search soft-cap; skip already ingested paths on loop > 0) ──
    for idx, file_path in enumerate(uploaded_files, start=1):
        if file_path in already_read_paths:
            continue

        pdf_source_id = f"REF_PDF_{idx}"
        if pdf_source_id in already_read_ids:
            continue

        try:
            pdf_res = pdf_parser(file_path)
            if pdf_res.full_text:
                sanitized_text = sanitize_external_data(pdf_res.full_text)
                title = pdf_res.metadata.get("title") or Path(file_path).name
                pdf_year = _extract_pdf_year(pdf_res.metadata)

                doc_entry = {
                    "source_id": pdf_source_id,
                    "title": title,
                    "content": sanitized_text,
                    "file_path": file_path,
                    "source_type": "uploaded_pdf",
                    "page_count": pdf_res.page_count,
                }
                documents_read.append(doc_entry)
                extra_sources.append(
                    SourceMetadata(
                        source_id=pdf_source_id,
                        title=str(title),
                        year=pdf_year,
                        source_type="uploaded_pdf",
                        tier=1,
                        credibility_tier=1,
                        content_snippet=sanitized_text[:240],
                        approved=True,
                    )
                )
                docs_processed += 1
                already_read_paths.add(file_path)
                already_read_ids.add(pdf_source_id)

                await vector_db.ingest_document(
                    session_id=session_id,
                    source_id=pdf_source_id,
                    content=sanitized_text,
                    source_type="uploaded_pdf",
                    title=str(title),
                    url=None,
                    year=pdf_year,
                    max_chunks=settings.pdf_max_chunks,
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

    logger.info(f"📖 Reader: Successfully ingested {len(documents_read)} new documents into Qdrant")

    return {
        "sources": extra_sources,
        "sources_found": extra_sources,
        "documents": documents_read,
        "documents_read": documents_read,
        "latest_new_source_ids": [],
        "status": "EXTRACTING",
        "errors": errors,
    }
