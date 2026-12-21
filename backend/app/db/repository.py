"""
PostgreSQL Repository Layer for Mowsis Deep Research Agent (Spec 02).

Persists and retrieves:
- `research_sessions`: lifecycle status, query metadata, loop/rewrite/token counters
- `sources`: candidate & approved sources keyed by (session_id, ref_id)
- `final_reports`: synthesized Markdown report, citations JSON, evaluation scores

Accepts an injectable `session_factory` so unit tests can run against in-memory SQLite
without requiring a live PostgreSQL instance.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.enums import SessionStatus
from app.db.models import FinalReport, ResearchSession, Source
from app.db.session import SyncSessionLocal


def _parse_status(status_str: str) -> SessionStatus:
    try:
        return SessionStatus(status_str)
    except ValueError:
        return SessionStatus.INITIALIZED


def _format_dt(dt: datetime | None) -> str:
    if dt is None:
        return datetime.now(UTC).isoformat().replace("+00:00", "Z")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


class ResearchRepository:
    """Synchronous SQLAlchemy repository invoked via asyncio.to_thread from async services."""

    def __init__(self, session_factory: Callable[[], Session] | None = None) -> None:
        self._session_factory: Callable[[], Session] = session_factory or SyncSessionLocal

    def upsert_session(
        self,
        *,
        session_id: str,
        user_query: str,
        depth_level: str,
        year_from: int | None,
        year_to: int | None,
        status: str,
        loop_count: int = 0,
        rewrite_count: int = 0,
        tokens_used: int = 0,
        active_seconds: float = 0.0,
    ) -> None:
        """Insert or update a `research_sessions` record."""
        db = self._session_factory()
        try:
            row = db.get(ResearchSession, session_id)
            parsed_status = _parse_status(status)
            if row is None:
                row = ResearchSession(
                    session_id=session_id,
                    user_query=user_query,
                    depth_level=depth_level,
                    year_from=year_from,
                    year_to=year_to,
                    status=parsed_status,
                    loop_count=loop_count,
                    rewrite_count=rewrite_count,
                    tokens_used=tokens_used,
                    active_seconds=active_seconds,
                )
                db.add(row)
            else:
                row.status = parsed_status
                row.loop_count = loop_count
                row.rewrite_count = rewrite_count
                row.tokens_used = tokens_used
                row.active_seconds = active_seconds
                row.updated_at = datetime.now(UTC)
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        """Fetch a persisted `research_sessions` snapshot, or None if not found."""
        db = self._session_factory()
        try:
            row = db.get(ResearchSession, session_id)
            if row is None:
                return None
            return {
                "session_id": row.session_id,
                "research_question": row.user_query,
                "depth": row.depth_level,
                "year_from": row.year_from,
                "year_to": row.year_to,
                "status": row.status.value if isinstance(row.status, SessionStatus) else str(row.status),
                "loop_count": row.loop_count,
                "rewrite_count": row.rewrite_count,
                "tokens_used": row.tokens_used,
                "active_seconds": float(row.active_seconds or 0.0),
                "created_at": _format_dt(row.created_at),
                "updated_at": _format_dt(row.updated_at),
            }
        finally:
            db.close()

    def upsert_sources(
        self,
        session_id: str,
        sources: list[dict[str, Any]],
        approved_ids: set[str] | None = None,
    ) -> None:
        """Upsert discovered/approved sources for a session keyed by (session_id, ref_id)."""
        if not sources:
            return
        db = self._session_factory()
        try:
            existing_rows = db.scalars(
                select(Source).where(Source.session_id == session_id)
            ).all()
            by_ref = {r.ref_id: r for r in existing_rows}

            for src in sources:
                ref_id = str(src.get("source_id") or src.get("ref_id") or "").strip()
                if not ref_id:
                    continue
                is_approved = (
                    ref_id in approved_ids
                    if approved_ids is not None
                    else bool(src.get("approved", True))
                )
                row = by_ref.get(ref_id)
                if row is None:
                    row = Source(
                        session_id=session_id,
                        ref_id=ref_id,
                        title=str(src.get("title") or "Untitled"),
                        url=src.get("url"),
                        doi=src.get("doi"),
                        year=src.get("year"),
                        citation_count=src.get("citation_count"),
                        tier=int(src.get("tier") or src.get("credibility_tier") or 2),
                        source_type=str(src.get("source_type") or "webpage"),
                        approved=is_approved,
                    )
                    db.add(row)
                    by_ref[ref_id] = row
                else:
                    row.title = str(src.get("title") or row.title)
                    row.url = src.get("url") or row.url
                    row.doi = src.get("doi") or row.doi
                    row.year = src.get("year") if src.get("year") is not None else row.year
                    if src.get("citation_count") is not None:
                        row.citation_count = src["citation_count"]
                    row.tier = int(src.get("tier") or src.get("credibility_tier") or row.tier)
                    row.approved = is_approved

            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def upsert_final_report(
        self,
        *,
        session_id: str,
        markdown_content: str,
        citations: list[dict[str, Any]],
        evaluation_scores: dict[str, Any],
    ) -> None:
        """Insert or update the `final_reports` row for a research session (race-safe)."""
        db = self._session_factory()
        try:
            row = db.scalar(
                select(FinalReport).where(FinalReport.session_id == session_id)
            )
            if row is None:
                row = FinalReport(
                    session_id=session_id,
                    markdown_content=markdown_content,
                    citations_json=citations,
                    evaluation_scores=evaluation_scores,
                )
                db.add(row)
            else:
                row.markdown_content = markdown_content
                row.citations_json = citations
                row.evaluation_scores = evaluation_scores
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(
                select(FinalReport).where(FinalReport.session_id == session_id)
            )
            if existing is None:
                raise
            existing.markdown_content = markdown_content
            existing.citations_json = citations
            existing.evaluation_scores = evaluation_scores
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def get_final_report(self, session_id: str) -> dict[str, Any] | None:
        """Fetch persisted report payload matching `ResearchReportResponse`, or None."""
        db = self._session_factory()
        try:
            session_row = db.get(ResearchSession, session_id)
            report_row = db.scalar(
                select(FinalReport).where(FinalReport.session_id == session_id)
            )
            if report_row is None:
                return None

            status_val = (
                session_row.status.value
                if session_row and isinstance(session_row.status, SessionStatus)
                else str(session_row.status)
                if session_row
                else SessionStatus.COMPLETED.value
            )
            citations_raw = report_row.citations_json
            citations: list[dict[str, Any]] = (
                list(citations_raw) if isinstance(citations_raw, list) else []
            )
            eval_scores: dict[str, Any] = (
                dict(report_row.evaluation_scores)
                if isinstance(report_row.evaluation_scores, dict)
                else {}
            )
            return {
                "session_id": session_id,
                "status": status_val,
                "markdown_content": report_row.markdown_content,
                "citations": citations,
                "evaluation_scores": eval_scores,
            }
        finally:
            db.close()
