/**
 * Vietnamese UI terminology, status maps, tooltips, and formatting helpers.
 * Ensures zero raw backend enums or English graph labels leak into the interface.
 */

import type {
  PendingInterruptType,
  ResearchGoal,
  ResearchStep,
  SessionStatus,
} from "../types/research";

export type StatusTone = "neutral" | "accent" | "success" | "warning" | "danger";

export interface SessionStatusMeta {
  label: string;
  tone: StatusTone;
  isRunning?: boolean;
}

export const SESSION_STATUS_META: Record<SessionStatus, SessionStatusMeta> = {
  INITIALIZED: { label: "Đang khởi tạo", tone: "accent", isRunning: true },
  PLANNING: { label: "Đang lập kế hoạch", tone: "accent", isRunning: true },
  WAITING_PLAN_APPROVAL: { label: "Chờ duyệt kế hoạch", tone: "warning" },
  SEARCHING: { label: "Đang tìm nguồn", tone: "accent", isRunning: true },
  WAITING_SOURCE_CURATION: { label: "Chờ chọn nguồn", tone: "warning" },
  READING: { label: "Đang đọc tài liệu", tone: "accent", isRunning: true },
  EXTRACTING: { label: "Đang bóc tách bằng chứng", tone: "accent", isRunning: true },
  REFLECTING: { label: "Đang phản tư & đánh giá", tone: "accent", isRunning: true },
  SYNTHESIZING: { label: "Đang tổng hợp báo cáo", tone: "accent", isRunning: true },
  WAITING_REPORT_APPROVAL: { label: "Chờ duyệt báo cáo", tone: "warning" },
  COMPLETED: { label: "Hoàn tất", tone: "success" },
  FAILED: { label: "Thất bại", tone: "danger" },
  CANCELLED: { label: "Đã hủy", tone: "danger" },
};

export function getSessionStatusMeta(status: SessionStatus | string): SessionStatusMeta {
  return (
    SESSION_STATUS_META[status as SessionStatus] ?? {
      label: "Đang xử lý",
      tone: "neutral",
    }
  );
}

export const STEP_LABELS: Record<ResearchStep, string> = {
  idle: "Khởi tạo",
  planning: "Lập kế hoạch",
  searching: "Tìm nguồn",
  reading: "Đọc tài liệu",
  extracting: "Bóc tách",
  reflecting: "Phản tư",
  synthesizing: "Tổng hợp",
  done: "Hoàn tất",
  error: "Dừng / Lỗi",
};

export const PIPELINE_STEPS: readonly ResearchStep[] = [
  "planning",
  "searching",
  "reading",
  "extracting",
  "reflecting",
  "synthesizing",
] as const;

export const GRAPH_NODE_NAME_LABELS: Record<string, string> = {
  planner: "Lập kế hoạch",
  plan_approval: "Duyệt kế hoạch",
  searcher: "Tìm nguồn",
  source_curation: "Chọn nguồn",
  reader: "Đọc tài liệu",
  extractor: "Bóc tách bằng chứng",
  kg_builder: "Xây dựng đồ thị tri thức",
  reflector: "Phản tư & chấm độ phủ",
  synthesizer: "Tổng hợp báo cáo",
  report_review: "Duyệt báo cáo",
};

export function getGraphNodeDisplayName(nodeName: string): string {
  return GRAPH_NODE_NAME_LABELS[nodeName] ?? nodeName;
}

export const RESEARCH_GOAL_LABELS: Record<ResearchGoal, string> = {
  overview: "Nhập môn & Tổng quan",
  technical: "So sánh Kỹ thuật",
  critical: "Phản biện & Khoảng trống",
};

export interface HitlStepMeta {
  step: 1 | 2 | 3;
  total: 3;
  indicator: string;
  title: string;
  dialogAriaLabel: string;
}

export const HITL_STEP_META: Record<PendingInterruptType, HitlStepMeta> = {
  WAITING_PLAN_APPROVAL: {
    step: 1,
    total: 3,
    indicator: "Cần bạn xác nhận · bước 1/3",
    title: "Duyệt kế hoạch nghiên cứu",
    dialogAriaLabel: "Phê duyệt kế hoạch nghiên cứu",
  },
  WAITING_SOURCE_CURATION: {
    step: 2,
    total: 3,
    indicator: "Cần bạn xác nhận · bước 2/3",
    title: "Chọn nguồn để đọc sâu",
    dialogAriaLabel: "Tuyển chọn nguồn tài liệu",
  },
  WAITING_REPORT_APPROVAL: {
    step: 3,
    total: 3,
    indicator: "Cần bạn xác nhận · bước 3/3",
    title: "Duyệt báo cáo nháp",
    dialogAriaLabel: "Duyệt báo cáo nháp",
  },
};

export const SOURCE_TYPE_LABELS: Record<string, string> = {
  paper: "Bài báo",
  webpage: "Trang web",
  uploaded_pdf: "PDF tải lên",
};

export function getSourceTypeLabel(sourceType?: string | null): string {
  if (!sourceType) return "Tài liệu";
  return SOURCE_TYPE_LABELS[sourceType] ?? sourceType;
}

export interface TierMeta {
  tier: 1 | 2 | 3;
  label: string;
  shortDesc: string;
  tooltip: string;
  tone: StatusTone;
}

export const TIER_META: Record<1 | 2 | 3, TierMeta> = {
  1: {
    tier: 1,
    label: "Tier 1",
    shortDesc: "Học thuật uy tín",
    tooltip:
      "Tier 1 — Nguồn học thuật độ tin cậy cao: bài báo bình duyệt, arXiv, hội nghị/tạp chí CNTT uy tín hoặc PDF nền tảng bạn tải lên.",
    tone: "accent",
  },
  2: {
    tier: 2,
    label: "Tier 2",
    shortDesc: "Tài liệu kỹ thuật",
    tooltip:
      "Tier 2 — Tài liệu kỹ thuật chính thức, báo cáo từ tổ chức nghiên cứu hoặc tài liệu kiến trúc có kiểm chứng.",
    tone: "neutral",
  },
  3: {
    tier: 3,
    label: "Tier 3",
    shortDesc: "Nguồn web / blog",
    tooltip:
      "Tier 3 — Bài viết blog, hướng dẫn cộng đồng hoặc nguồn web phổ thông chưa qua bình duyệt học thuật.",
    tone: "warning",
  },
};

export function getTierMeta(tier?: number | null): TierMeta {
  if (tier === 1) return TIER_META[1];
  if (tier === 3) return TIER_META[3];
  return TIER_META[2];
}

export const GRAPH_NODE_TYPE_LABELS: Record<string, string> = {
  Source: "Nguồn",
  Paper: "Nguồn",
  Concept: "Khái niệm",
  Author: "Tác giả",
  Finding: "Phát hiện",
};

export function getGraphNodeTypeLabel(label: string): string {
  return GRAPH_NODE_TYPE_LABELS[label] ?? label;
}

export interface GraphRelationMeta {
  label: string;
  tooltip: string;
}

export const GRAPH_RELATION_META: Record<string, GraphRelationMeta> = {
  DISCUSSES: {
    label: "Thảo luận",
    tooltip: "Nguồn tài liệu này trình bày hoặc phân tích khái niệm được liên kết.",
  },
  AUTHORED: {
    label: "Tác giả",
    tooltip: "Tác giả tham gia biên soạn nguồn tài liệu được liên kết.",
  },
  CITES: {
    label: "Trích dẫn",
    tooltip: "Nguồn tài liệu này trích dẫn trực tiếp tài liệu kia.",
  },
  EXTRACTED_FROM: {
    label: "Trích xuất từ",
    tooltip: "Phát hiện khoa học này được bóc tách từ nguồn tài liệu tương ứng.",
  },
  SUPPORTS: {
    label: "Hỗ trợ",
    tooltip: "Phát hiện này củng cố hoặc xác nhận kết quả của phát hiện được liên kết.",
  },
  CONTRADICTS: {
    label: "Mâu thuẫn",
    tooltip: "Phát hiện này có kết quả hoặc nhận định trái ngược với phát hiện kia.",
  },
};

export function getGraphRelationMeta(relType: string): GraphRelationMeta {
  return (
    GRAPH_RELATION_META[relType] ?? {
      label: relType,
      tooltip: `Quan hệ liên kết (${relType}) trong đồ thị tri thức.`,
    }
  );
}

/** Format an ISO timestamp or Date strictly as 24-hour `HH:mm:ss`. */
export function formatTime24(value: string | Date): string {
  const d = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(d.getTime())) return "--:--:--";
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  return `${hh}:${mm}:${ss}`;
}

/** Extract clean domain name (without `www.`) from a URL. */
export function extractDomain(url?: string | null): string | null {
  if (!url) return null;
  try {
    const host = new URL(url).hostname;
    return host.replace(/^www\./i, "");
  } catch {
    return null;
  }
}

/** Format byte size into readable KB / MB string. */
export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
