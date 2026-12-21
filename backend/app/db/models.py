"""
SQLAlchemy ORM models corresponding to PostgreSQL schema in docs/spec/02_data_and_api.md.

Tables:
- users
- user_preferences
- research_sessions
- sources
- source_feedback
- final_reports
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base
from app.db.enums import SessionStatus

# Use JSONB on PostgreSQL, standard JSON on other engines (e.g. SQLite in unit tests)
JSONType = JSON().with_variant(JSONB, "postgresql")


def _gen_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_gen_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    preferences: Mapped[list[UserPreference]] = relationship(
        "UserPreference", back_populates="user", cascade="all, delete-orphan"
    )
    sessions: Mapped[list[ResearchSession]] = relationship("ResearchSession", back_populates="user")
    feedback: Mapped[list[SourceFeedback]] = relationship(
        "SourceFeedback", back_populates="user", cascade="all, delete-orphan"
    )


class UserPreference(Base):
    __tablename__ = "user_preferences"

    preference_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_gen_uuid)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    negative_domains: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    disliked_patterns: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    preferred_types: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    min_citation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    user: Mapped[User] = relationship("User", back_populates="preferences")


class ResearchSession(Base):
    __tablename__ = "research_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_gen_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_query: Mapped[str] = mapped_column(Text, nullable=False)
    depth_level: Mapped[str] = mapped_column(String(32), default="standard", nullable=False)
    year_from: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year_to: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[SessionStatus] = mapped_column(
        Enum(SessionStatus, name="session_status_enum", native_enum=False),
        default=SessionStatus.INITIALIZED,
        nullable=False,
        index=True,
    )
    loop_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rewrite_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Agent working seconds (HITL waits excluded); lets the timeout survive a backend restart.
    active_seconds: Mapped[float] = mapped_column(Float, default=0.0, server_default="0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped[User | None] = relationship("User", back_populates="sessions")
    sources: Mapped[list[Source]] = relationship(
        "Source", back_populates="session", cascade="all, delete-orphan"
    )
    report: Mapped[FinalReport | None] = relationship(
        "FinalReport", back_populates="session", uselist=False, cascade="all, delete-orphan"
    )


class Source(Base):
    __tablename__ = "sources"

    source_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_gen_uuid)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("research_sessions.session_id", ondelete="CASCADE"), nullable=False, index=True
    )
    ref_id: Mapped[str] = mapped_column(String(32), nullable=False)  # 'REF_1', 'REF_2', etc.
    title: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    doi: Mapped[str | None] = mapped_column(String(255), nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    citation_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tier: Mapped[int] = mapped_column(Integer, default=2, nullable=False)  # 1-3
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # paper | webpage | uploaded_pdf
    approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    session: Mapped[ResearchSession] = relationship("ResearchSession", back_populates="sources")
    feedback: Mapped[list[SourceFeedback]] = relationship(
        "SourceFeedback", back_populates="source", cascade="all, delete-orphan"
    )


class SourceFeedback(Base):
    __tablename__ = "source_feedback"

    feedback_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_gen_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=True, index=True
    )
    source_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("sources.source_id", ondelete="CASCADE"), nullable=False, index=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    rule_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user: Mapped[User | None] = relationship("User", back_populates="feedback")
    source: Mapped[Source] = relationship("Source", back_populates="feedback")


class FinalReport(Base):
    __tablename__ = "final_reports"

    report_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_gen_uuid)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("research_sessions.session_id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    markdown_content: Mapped[str] = mapped_column(Text, nullable=False)
    citations_json: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONType, nullable=True)
    evaluation_scores: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    session: Mapped[ResearchSession] = relationship("ResearchSession", back_populates="report")
