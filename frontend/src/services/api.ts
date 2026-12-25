/**
 * API service — handles REST communication with the FastAPI backend (W5-1, W5-4, W5-5, W5-7).
 */

import type {
  GraphData,
  GraphNodeDetail,
  ReportLanguage,
  ReportTranslateResponse,
  ResearchReportResponse,
  ResearchResumeRequest,
  ResearchSessionStatusResponse,
  ResearchStartRequest,
  ResearchStartResponse,
} from "../types/research";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000/api/v1";

class ApiService {
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  private async request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
    const response = await fetch(`${this.baseUrl}${endpoint}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
      },
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: `HTTP ${response.status}` }));
      const detail =
        typeof error.detail === "string"
          ? error.detail
          : Array.isArray(error.detail)
            ? error.detail.map((d: { msg?: string }) => d.msg).join("; ")
            : `HTTP ${response.status}`;
      throw new Error(detail);
    }

    return response.json();
  }

  /** POST /research/start */
  async startResearch(data: ResearchStartRequest): Promise<ResearchStartResponse> {
    return this.request<ResearchStartResponse>("/research/start", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  /** POST /research/upload-pdf (supports upload-first without sessionId or legacy with sessionId) */
  async uploadPdf(
    file: File,
    sessionId?: string
  ): Promise<{ file_id: string; filename: string; size_bytes: number; status: string }> {
    const formData = new FormData();
    formData.append("file", file);
    if (sessionId) {
      formData.append("session_id", sessionId);
    }

    const response = await fetch(`${this.baseUrl}/research/upload-pdf`, {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: "Upload PDF thất bại" }));
      throw new Error(err.detail || "Upload PDF thất bại");
    }

    return response.json();
  }

  /** GET /research/{sessionId} */
  async getStatus(sessionId: string): Promise<ResearchSessionStatusResponse> {
    return this.request<ResearchSessionStatusResponse>(`/research/${sessionId}`);
  }

  /** POST /research/{sessionId}/resume */
  async resumeResearch(
    sessionId: string,
    data: ResearchResumeRequest
  ): Promise<ResearchSessionStatusResponse> {
    return this.request<ResearchSessionStatusResponse>(`/research/${sessionId}/resume`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  /** POST /research/{sessionId}/cancel */
  async cancelResearch(sessionId: string): Promise<ResearchSessionStatusResponse> {
    return this.request<ResearchSessionStatusResponse>(`/research/${sessionId}/cancel`, {
      method: "POST",
    });
  }

  /** GET /research/{sessionId}/report */
  async getReport(sessionId: string): Promise<ResearchReportResponse> {
    return this.request<ResearchReportResponse>(`/research/${sessionId}/report`);
  }

  /** POST /research/{sessionId}/translate */
  async translateReport(
    sessionId: string,
    targetLanguage: ReportLanguage,
    version?: number
  ): Promise<ReportTranslateResponse> {
    return this.request<ReportTranslateResponse>(`/research/${sessionId}/translate`, {
      method: "POST",
      body: JSON.stringify({
        target_language: targetLanguage,
        ...(version !== undefined ? { version } : {}),
      }),
    });
  }

  /** GET /research/{sessionId}/export?format=md|pdf|bib[&lang=vi|en] */
  async exportReport(
    sessionId: string,
    format: "md" | "pdf" | "bib",
    lang?: ReportLanguage
  ): Promise<Blob> {
    const langQuery = lang ? `&lang=${lang}` : "";
    const response = await fetch(
      `${this.baseUrl}/research/${sessionId}/export?format=${format}${langQuery}`
    );

    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: "Xuất báo cáo thất bại" }));
      throw new Error(err.detail || "Xuất báo cáo thất bại");
    }

    return response.blob();
  }

  /** GET /research/{sessionId}/graph */
  async getKnowledgeGraph(sessionId: string): Promise<GraphData> {
    return this.request<GraphData>(`/research/${sessionId}/graph`);
  }

  /** GET /graph/node/{nodeId}?session_id=... */
  async getGraphNodeDetail(nodeId: string, sessionId?: string): Promise<GraphNodeDetail> {
    const query = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : "";
    return this.request<GraphNodeDetail>(`/graph/node/${encodeURIComponent(nodeId)}${query}`);
  }
}

export const api = new ApiService(API_BASE);
