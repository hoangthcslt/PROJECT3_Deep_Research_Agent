/**
 * TypeScript type definitions for the Mowsis Deep Research Agent frontend.
 * Mirrors docs/spec/02_data_and_api.md and backend Pydantic schemas.
 */

export type SessionStatus =
  | "INITIALIZED"
  | "PLANNING"
  | "WAITING_PLAN_APPROVAL"
  | "SEARCHING"
  | "WAITING_SOURCE_CURATION"
  | "READING"
  | "EXTRACTING"
  | "REFLECTING"
  | "SYNTHESIZING"
  | "WAITING_REPORT_APPROVAL"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export type ResearchStep =
  | "idle"
  | "planning"
  | "searching"
  | "reading"
  | "extracting"
  | "reflecting"
  | "synthesizing"
  | "done"
  | "error";

export interface ResearchSubQuestion {
  id: string;
  question: string;
  target_source: "academic" | "web";
  status?: "pending" | "completed" | "failed";
}

export interface SourceMetadata {
  source_id: string;
  url?: string | null;
  doi?: string | null;
  title: string;
  authors: string[];
  year?: number | null;
  source_type: "paper" | "webpage" | "uploaded_pdf";
  content_snippet?: string | null;
  tier?: 1 | 2 | 3;
  credibility_tier?: 1 | 2 | 3;
  citation_count?: number | null;
  approved?: boolean;
}

export interface ResearchStartRequest {
  question: string;
  depth: "quick" | "standard" | "deep";
  year_from?: number | null;
  year_to?: number | null;
  urls: string[];
}

export interface ResearchStartResponse {
  session_id: string;
  status: SessionStatus;
}

export interface ResearchResumeRequest {
  action: "approve" | "modify" | "rewrite" | "cancel";
  plan?: ResearchSubQuestion[];
  approved_source_ids?: string[];
  feedback?: string;
  sections?: string[];
  payload?: Record<string, unknown>;
}

export type PendingInterruptType =
  | "WAITING_PLAN_APPROVAL"
  | "WAITING_SOURCE_CURATION"
  | "WAITING_REPORT_APPROVAL";

export interface PendingInterrupt {
  type: PendingInterruptType;
  plan?: ResearchSubQuestion[];
  sources?: SourceMetadata[];
  report_draft?: string;
  sources_count?: number;
  rewrite_count?: number;
  max_rewrites?: number;
  message?: string;
}

export interface ResearchSessionStatusResponse {
  session_id: string;
  research_question: string;
  depth: string;
  status: SessionStatus;
  loop_count: number;
  rewrite_count: number;
  max_rewrites: number;
  tokens_used: number;
  token_budget: number;
  coverage_score: number;
  pending_interrupt: PendingInterrupt | null;
  created_at: string;
  updated_at: string;
}

export interface ResearchReportResponse {
  session_id: string;
  status: SessionStatus;
  markdown_content: string;
  citations: SourceMetadata[];
  evaluation_scores: {
    coverage_score?: number;
    sub_question_scores?: Record<string, number>;
    loop_count?: number;
    rewrite_count?: number;
    tokens_used?: number;
  };
}

export type WSEventType =
  | "PLAN_CREATED"
  | "WAITING_APPROVAL"
  | "SEARCHING"
  | "PAPERS_FOUND"
  | "WAITING_SOURCE_CURATION"
  | "READING"
  | "NODE_STARTED"
  | "THOUGHT_DELTA"
  | "NODE_COMPLETED"
  | "TOKEN_USAGE"
  | "WAITING_REPORT_APPROVAL"
  | "RESEARCH_COMPLETED"
  | "ERROR"
  | "HEARTBEAT";

export interface WSEventEnvelope {
  v: number;
  event_id: number;
  session_id: string;
  type: WSEventType;
  ts: string;
  payload: Record<string, unknown>;
}

export interface LogEntry {
  eventId?: number;
  timestamp: string;
  message: string;
  type: "info" | "agent" | "warning" | "error";
}

export interface GraphNode {
  id: string;
  label: string;
  properties: Record<string, unknown>;
}

export interface GraphLink {
  source: string;
  target: string;
  type: string;
}

export interface GraphData {
  enabled: boolean;
  nodes: GraphNode[];
  links: GraphLink[];
}

export interface GraphNodeDetail {
  enabled: boolean;
  node: GraphNode | null;
  neighbors: Array<{
    id: string;
    label: string;
    relationship: string;
    properties: Record<string, unknown>;
  }>;
}
