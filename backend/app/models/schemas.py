"""
Pydantic v2 models for data contracts across the entire pipeline.
Maps directly from brainstorm: tool_api_data_contracts.md
"""

from typing import Any, Literal

from pydantic import BaseModel, Field

# ═══════════════════════════════════════════════
#  Research Planning Models
# ═══════════════════════════════════════════════

class ResearchSubQuestion(BaseModel):
    """A sub-question decomposed from the main research question."""
    id: str = Field(description="Unique ID, e.g. 'sq_1', 'sq_2'")
    question: str = Field(description="The sub-question text (in English for optimal search)")
    target_source: str = Field(
        description="Preferred source: 'academic' (Semantic Scholar) or 'web' (Tavily)"
    )
    status: str = Field(
        default="pending",
        description="Status: 'pending', 'completed', 'failed'"
    )
    rationale: str = Field(
        default="",
        description="Short user-language explanation of why this sub-question matters",
    )


# ═══════════════════════════════════════════════
#  Source & Document Models
# ═══════════════════════════════════════════════

class AuthorInfo(BaseModel):
    """Author detail containing identifier and display name."""
    author_id: str | None = Field(default=None, description="Semantic Scholar authorId or generated hash")
    name: str = Field(description="Author display name")


class SourceMetadata(BaseModel):
    """Metadata for a discovered source (paper, web article, uploaded PDF)."""
    source_id: str = Field(description="Unique reference ID, e.g. 'REF_1', 'REF_2'")
    url: str | None = None
    title: str
    authors: list[str] = Field(default_factory=list)
    author_details: list[AuthorInfo] = Field(default_factory=list)
    year: int | None = None
    doi: str | None = Field(default=None, description="DOI identifier, e.g. '10.48550/arXiv.1706.03762'")
    source_type: str = Field(description="'paper', 'webpage', 'uploaded_pdf'")
    content_snippet: str | None = Field(
        default=None,
        description="Short snippet or abstract for preview"
    )
    tier: int = Field(
        default=2,
        description="Source trust level: 1=Academic, 2=Official docs, 3=Blogs"
    )
    credibility_tier: int = Field(
        default=2,
        description="Alias for tier"
    )
    citation_count: int | None = None
    approved: bool = Field(default=True, description="HITL approval state")


# ═══════════════════════════════════════════════
#  Knowledge Extraction Models
# ═══════════════════════════════════════════════

class ExtractedFinding(BaseModel):
    """A key finding extracted from a document with evidence and source mapping."""
    claim: str = Field(description="The core claim or factual finding")
    evidence: str = Field(description="Supporting evidence or quote from the source")
    source_ids: list[str] = Field(description="References back to SourceMetadata.source_id")
    confidence_score: float = Field(
        ge=0.0, le=1.0,
        description="Confidence level from 0.0 to 1.0"
    )


class Entity(BaseModel):
    """An entity extracted for the Knowledge Graph."""
    name: str = Field(description="Entity name (e.g., 'LangGraph', 'Transformer', 'ReAct')")
    type: str = Field(description="Entity type: 'Technology', 'Methodology', 'Metric', 'Author'")
    description: str = Field(description="Brief description of the entity's role")


class ExtractedKnowledge(BaseModel):
    """Complete knowledge extraction result from a document."""
    findings: list[ExtractedFinding] = Field(default_factory=list)
    entities: list[Entity] = Field(default_factory=list)
    citations: list[str] = Field(
        default_factory=list,
        description="Authors/sources cited within the document"
    )


class KnowledgeGap(BaseModel):
    """A gap in knowledge identified during reflection."""
    missing_aspect: str = Field(description="What aspect is missing or incomplete")
    suggested_query: str = Field(description="Suggested search query to fill the gap")
    target_source: str = Field(description="'academic' or 'web'")


# ═══════════════════════════════════════════════
#  Tool Output Models
# ═══════════════════════════════════════════════

class PaperSearchResult(BaseModel):
    """Result from Semantic Scholar API search."""
    paper_id: str
    title: str
    abstract: str | None = "No abstract available"
    authors: list[str] = Field(default_factory=list)
    author_details: list[AuthorInfo] = Field(default_factory=list)
    citation_count: int = 0
    year: int | None = None
    doi: str | None = None
    url: str
    open_access_pdf: str | None = None


class WebSearchResult(BaseModel):
    """Result from Tavily web search."""
    title: str
    url: str
    content_snippet: str
    relevance_score: float = 0.0


class WebScrapeResult(BaseModel):
    """Result from reading/scraping a URL via Jina Reader."""
    url: str
    title: str
    full_text: str
    extracted_date: str


class PDFParseResult(BaseModel):
    """Result from parsing an uploaded PDF."""
    file_path: str
    page_count: int
    metadata: dict[str, Any] = Field(default_factory=dict)
    tables_detected: int = 0
    is_scanned: bool = Field(default=False, description="True if PDF appears to be a scanned image lacking OCR text layer")
    warning: str | None = None
    full_text: str


# ═══════════════════════════════════════════════
#  API Request / Response Models
# ═══════════════════════════════════════════════

class ResearchStartRequest(BaseModel):
    """Request body for POST /api/v1/research/start"""
    question: str = Field(min_length=5, max_length=2000, description="The research question")
    depth: str = Field(
        default="standard",
        pattern="^(quick|standard|deep)$",
        description="Research depth: 'quick' (1 loop), 'standard' (2 loops), 'deep' (3 loops)",
    )
    year_from: int | None = Field(default=None, ge=1950, le=2100)
    year_to: int | None = Field(default=None, ge=1950, le=2100)
    urls: list[str] = Field(
        default_factory=list,
        description="Optional list of URLs for the agent to prioritize reading",
    )
    uploaded_file_ids: list[str] = Field(
        default_factory=list,
        description="Optional pre-uploaded PDF file IDs returned by POST /api/v1/research/upload-pdf",
    )
    research_goal: Literal["overview", "technical", "critical"] = Field(
        default="technical",
        description="Research orientation: 'overview' (intro/taxonomy), 'technical' (SOTA/benchmarks), or 'critical' (limitations/gaps)",
    )
    auto_approve_plan: bool = Field(
        default=False,
        description="If True, skips HITL 1 interrupt unless a domain scope warning requires human confirmation",
    )
    output_language: Literal["auto", "vi", "en"] = Field(
        default="auto",
        description="Target report synthesis language: 'auto' (match query), 'vi' (Vietnamese), or 'en' (English)",
    )


class ResearchStartResponse(BaseModel):
    """Response body for POST /api/v1/research/start"""
    session_id: str
    status: str = "INITIALIZED"


class ResearchResumeRequest(BaseModel):
    """Request body for POST /api/v1/research/{session_id}/resume (HITL response)"""
    action: str = Field(description="'approve', 'modify', 'replan', 'rewrite', 'cancel'")
    payload: dict[str, Any] = Field(
        default_factory=dict,
        description="Modified plan, approved_source_ids, or rewrite feedback & sections",
    )
    # Top-level convenience fields matching Spec 02 body `{action, ...}`
    plan: list[dict[str, Any]] | None = None
    approved_source_ids: list[str] | None = None
    feedback: str | None = None
    sections: list[str] | None = None
    rewrite_mode: Literal["rewrite_only", "re_search"] = Field(
        default="rewrite_only",
        description="HITL 3 rewrite mode: 'rewrite_only' (existing findings) or 're_search' (bounded 1-loop search)",
    )
    selected_version: int | None = Field(
        default=None,
        ge=0,
        description="Optional draft version index (0, 1, 2) to finalize/rollback on HITL 3 approval",
    )
    selected_language: Literal["vi", "en"] | None = Field(
        default=None,
        description="Optional cached translated language ('vi' | 'en') to finalize on HITL 3 approval",
    )


class ReportTranslateRequest(BaseModel):
    """Request body for POST /api/v1/research/{session_id}/translate"""
    target_language: Literal["vi", "en"] = Field(description="Target language: 'vi' or 'en'")
    version: int | None = Field(default=None, ge=0, description="Optional draft version index to translate")


class ReportTranslateResponse(BaseModel):
    """Response body for POST /api/v1/research/{session_id}/translate"""
    session_id: str
    version: int
    target_language: Literal["vi", "en"]
    markdown_content: str
    cached: bool = False
    citations_preserved: bool = True
    missing_citations: list[str] = Field(default_factory=list)
    warning: str | None = None
    tokens_used: int = 0


class ResearchSessionStatusResponse(BaseModel):
    """Response body for GET /api/v1/research/{session_id} and resume/cancel."""
    session_id: str
    research_question: str
    depth: str
    status: str
    loop_count: int = 0
    rewrite_count: int = 0
    max_rewrites: int = 2
    tokens_used: int = 0
    token_budget: int = 150_000
    coverage_score: float = 0.0
    pending_interrupt: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: str
    updated_at: str


class ResearchReportResponse(BaseModel):
    """Response body for GET /api/v1/research/{session_id}/report"""
    session_id: str
    status: str
    markdown_content: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    evaluation_scores: dict[str, Any] = Field(default_factory=dict)


class GraphDataResponse(BaseModel):
    """Response body for GET /api/v1/research/{session_id}/graph"""
    enabled: bool = True
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    links: list[dict[str, Any]] = Field(default_factory=list)


# ═══════════════════════════════════════════════
#  WebSocket Message Protocol
# ═══════════════════════════════════════════════

class WSMessage(BaseModel):
    """Standard WebSocket message envelope."""
    event: str = Field(
        description="Event type: 'STEP_UPDATE', 'LOG_STREAM', 'HITL_TRIGGER', "
                    "'REPORT_CHUNK', 'DONE', 'ERROR'"
    )
    timestamp: str
    data: dict[str, Any] = Field(default_factory=dict)
