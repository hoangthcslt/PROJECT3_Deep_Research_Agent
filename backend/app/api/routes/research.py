"""
REST API Routes for Research Operations (W5-1, W5-5, W5-7).

Spec compliance:
- docs/spec/02_data_and_api.md (REST endpoints & error codes 422, 404, 409, 503)
- docs/spec/01_use_cases.md (UC-01, UC-03, UC-08, UC-09, UC-12, UC-14)
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.config import settings
from app.guardrails.content_safety import validate_research_query
from app.models.schemas import (
    GraphDataResponse,
    ReportTranslateRequest,
    ReportTranslateResponse,
    ResearchReportResponse,
    ResearchResumeRequest,
    ResearchSessionStatusResponse,
    ResearchStartRequest,
    ResearchStartResponse,
)
from app.services.neo4j_service import neo4j_service
from app.services.session_runner import (
    SessionConflictError,
    SessionNotFoundError,
    SessionValidationError,
    session_runner,
)
from app.services.upload_service import (
    PDFValidationError,
    claim_pending_uploads,
    save_validated_pdf,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/start", response_model=ResearchStartResponse)
async def start_research(request: ResearchStartRequest) -> ResearchStartResponse:
    """
    POST /api/v1/research/start
    Validate topic safety, create session, and launch LangGraph pipeline as a background task.
    """
    if request.year_from and request.year_to and request.year_from > request.year_to:
        raise HTTPException(status_code=422, detail="year_from must be <= year_to.")

    for raw_url in request.urls:
        cleaned_url = raw_url.strip()
        if not cleaned_url:
            continue
        parsed = urlparse(cleaned_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid priority URL '{cleaned_url}': must use http:// or https://.",
            )

    rejection = validate_research_query(request.question)
    if rejection:
        raise HTTPException(status_code=422, detail=rejection)

    session_id: str | None = None
    uploaded_files: list[str] = []
    if request.uploaded_file_ids:
        session_id = str(uuid.uuid4())
        try:
            uploaded_files = await asyncio.to_thread(
                claim_pending_uploads,
                request.uploaded_file_ids,
                session_id,
            )
        except PDFValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    record = await session_runner.start_session(
        question=request.question,
        depth=request.depth,
        year_from=request.year_from,
        year_to=request.year_to,
        uploaded_files=uploaded_files,
        priority_urls=request.urls,
        session_id=session_id,
        research_goal=request.research_goal,
        auto_approve_plan=request.auto_approve_plan,
        output_language=request.output_language,
    )
    logger.info("Research session started: %s", record.session_id)

    return ResearchStartResponse(
        session_id=record.session_id,
        status=record.status,
    )


@router.post("/upload-pdf")
async def upload_pdf(
    file: UploadFile = File(...),
    session_id: str | None = Form(default=None),
) -> dict[str, Any]:
    """
    POST /api/v1/research/upload-pdf
    Safely validate MIME/magic bytes (%PDF-), size (<= 25 MB), sanitize filename,
    and store outside the web root (W5-7).

    Supports both:
    - Upload-first flow (`session_id` omitted): stores in `_pending` and returns `file_id`
      to pass into `POST /api/v1/research/start` as `uploaded_file_ids`.
    - Legacy post-start flow (`session_id` provided): verifies session exists and attaches immediately.
    """
    normalized_session_id = session_id.strip() if session_id and session_id.strip() else None
    if normalized_session_id is not None:
        try:
            # Ensure session exists (in memory or PostgreSQL) before accepting file
            await session_runner.aget_status(normalized_session_id)
        except SessionNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        content = await file.read()
        saved = await save_validated_pdf(
            session_id=normalized_session_id,
            filename=file.filename,
            content=content,
            content_type=file.content_type,
        )
    except PDFValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        await file.close()

    if normalized_session_id is not None:
        session_runner.attach_uploaded_file(normalized_session_id, str(saved.stored_path))
        logger.info(
            "Safe PDF uploaded for session=%s file_id=%s (%d bytes)",
            normalized_session_id,
            saved.file_id,
            saved.size_bytes,
        )
    else:
        logger.info(
            "Safe PDF pre-uploaded (pending) file_id=%s (%d bytes)",
            saved.file_id,
            saved.size_bytes,
        )

    return {
        "file_id": saved.file_id,
        "filename": saved.safe_name,
        "size_bytes": saved.size_bytes,
        "status": "uploaded",
    }


@router.get("/{session_id}", response_model=ResearchSessionStatusResponse)
async def get_research_status(session_id: str) -> ResearchSessionStatusResponse:
    """GET /api/v1/research/{session_id} — current status and pending HITL snapshot."""
    try:
        status_data = await session_runner.aget_status(session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ResearchSessionStatusResponse(**status_data)


@router.post("/{session_id}/resume", response_model=ResearchSessionStatusResponse)
async def resume_research(
    session_id: str,
    request: ResearchResumeRequest,
) -> ResearchSessionStatusResponse:
    """
    POST /api/v1/research/{session_id}/resume
    Idempotent HITL resume supporting both nested `payload` and flat spec 02 fields.
    """
    merged_payload: dict[str, Any] = dict(request.payload)
    if request.plan is not None:
        merged_payload["plan"] = request.plan
    if request.approved_source_ids is not None:
        merged_payload["approved_source_ids"] = request.approved_source_ids
    if request.feedback is not None:
        merged_payload["feedback"] = request.feedback
    if request.sections is not None:
        merged_payload["sections"] = request.sections
    if request.rewrite_mode != "rewrite_only" or "rewrite_mode" not in merged_payload:
        merged_payload["rewrite_mode"] = request.rewrite_mode
    if request.selected_version is not None:
        merged_payload["selected_version"] = request.selected_version
    if request.selected_language is not None:
        merged_payload["selected_language"] = request.selected_language

    try:
        status_data = await session_runner.resume_session(
            session_id=session_id,
            action=request.action,
            payload=merged_payload,
        )
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SessionValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SessionConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return ResearchSessionStatusResponse(**status_data)


@router.post("/{session_id}/cancel", response_model=ResearchSessionStatusResponse)
async def cancel_research(session_id: str) -> ResearchSessionStatusResponse:
    """POST /api/v1/research/{session_id}/cancel — cancel an active or paused session."""
    try:
        status_data = await session_runner.cancel_session(session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ResearchSessionStatusResponse(**status_data)


@router.post("/{session_id}/translate", response_model=ReportTranslateResponse)
async def translate_research_report(
    session_id: str,
    request: ReportTranslateRequest,
) -> ReportTranslateResponse:
    """
    POST /api/v1/research/{session_id}/translate
    On-demand Protected-Token translation between Vietnamese and English (cached per version+language).
    Available while paused at HITL 3 (`WAITING_REPORT_APPROVAL`) or after completion (`COMPLETED`).
    """
    try:
        translated = await session_runner.translate_report(
            session_id=session_id,
            target_language=request.target_language,
            version=request.version,
        )
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SessionValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SessionConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return ReportTranslateResponse(**translated)


@router.get("/{session_id}/report", response_model=ResearchReportResponse)
async def get_research_report(session_id: str) -> ResearchReportResponse:
    """GET /api/v1/research/{session_id}/report — return synthesized Markdown report & citations."""
    try:
        report_data = await session_runner.aget_report_data(session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if report_data is None:
        raise HTTPException(status_code=404, detail="Report is not ready yet for this session.")

    return ResearchReportResponse(**report_data)


@router.get("/{session_id}/graph", response_model=GraphDataResponse)
async def get_knowledge_graph(session_id: str) -> GraphDataResponse:
    """
    GET /api/v1/research/{session_id}/graph
    Retrieve Neo4j knowledge graph subgraph for this session (UC-09, W5-5).
    Returns `{enabled: false}` when ENABLE_NEO4J=false, or 503 if Neo4j is unreachable.
    """
    if not settings.enable_neo4j or not neo4j_service.enabled:
        return GraphDataResponse(enabled=False, nodes=[], links=[])

    try:
        graph_data = await neo4j_service.get_session_graph(session_id)
    except Exception as exc:
        logger.error("Neo4j query failed for session %s: %s", session_id, exc)
        raise HTTPException(
            status_code=503,
            detail="Neo4j knowledge graph service is currently unavailable.",
        ) from exc

    return GraphDataResponse(**graph_data)
