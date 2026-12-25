/**
 * useResearchWebSocket — React hook managing v1 WebSocket streaming,
 * automatic reconnect with last_event_id replay, and UI state machine (W5-2, W5-3).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../services/api";
import type {
  LogEntry,
  PendingInterrupt,
  ResearchStep,
  SessionStatus,
  SourceMetadata,
  WSEventEnvelope,
} from "../types/research";
import { getGraphNodeDisplayName } from "../utils/labels";
import { parseGuardrailError } from "../utils/researchDraft";

function resolveWsBase(): string {
  const configured = import.meta.env.VITE_WS_URL;
  if (configured === "same-origin" && typeof window !== "undefined") {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${window.location.host}`;
  }
  return configured || "ws://localhost:8000";
}

const WS_BASE = resolveWsBase();

function statusToStep(status: SessionStatus): ResearchStep {
  switch (status) {
    case "INITIALIZED":
    case "PLANNING":
    case "WAITING_PLAN_APPROVAL":
      return "planning";
    case "SEARCHING":
    case "WAITING_SOURCE_CURATION":
      return "searching";
    case "READING":
      return "reading";
    case "EXTRACTING":
      return "extracting";
    case "REFLECTING":
      return "reflecting";
    case "SYNTHESIZING":
    case "WAITING_REPORT_APPROVAL":
      return "synthesizing";
    case "COMPLETED":
      return "done";
    case "FAILED":
    case "CANCELLED":
      return "error";
    default:
      return "idle";
  }
}

function statusToProgress(status: SessionStatus): number {
  const map: Record<SessionStatus, number> = {
    INITIALIZED: 5,
    PLANNING: 12,
    WAITING_PLAN_APPROVAL: 20,
    SEARCHING: 35,
    WAITING_SOURCE_CURATION: 45,
    READING: 58,
    EXTRACTING: 70,
    REFLECTING: 80,
    SYNTHESIZING: 90,
    WAITING_REPORT_APPROVAL: 95,
    COMPLETED: 100,
    FAILED: 100,
    CANCELLED: 100,
  };
  return map[status] ?? 0;
}

export interface UseResearchWebSocketReturn {
  isConnected: boolean;
  status: SessionStatus;
  researchQuestion: string;
  currentStep: ResearchStep;
  progress: number;
  tokensUsed: number;
  tokenBudget: number;
  loopCount: number;
  rewriteCount: number;
  maxRewrites: number;
  coverageScore: number;
  sources: SourceMetadata[];
  logs: LogEntry[];
  pendingInterrupt: PendingInterrupt | null;
  errorMessage: string | null;
  clearInterrupt: (expected?: PendingInterrupt | null) => void;
  refreshStatus: () => Promise<void>;
}

export function useResearchWebSocket(
  sessionId: string | null
): UseResearchWebSocketReturn {
  const wsRef = useRef<WebSocket | null>(null);
  const lastEventIdRef = useRef<number>(0);
  const reconnectTimerRef = useRef<number | null>(null);
  const isUnmountedRef = useRef<boolean>(false);

  const [isConnected, setIsConnected] = useState(false);
  const [status, setStatus] = useState<SessionStatus>("INITIALIZED");
  const [researchQuestion, setResearchQuestion] = useState("");
  const [tokensUsed, setTokensUsed] = useState(0);
  const [tokenBudget, setTokenBudget] = useState(150_000);
  const [loopCount, setLoopCount] = useState(0);
  const [rewriteCount, setRewriteCount] = useState(0);
  const [maxRewrites, setMaxRewrites] = useState(2);
  const [coverageScore, setCoverageScore] = useState(0);
  const [sources, setSources] = useState<SourceMetadata[]>([]);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [pendingInterrupt, setPendingInterrupt] = useState<PendingInterrupt | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const appendLog = useCallback((type: LogEntry["type"], message: string, eventId?: number) => {
    setLogs((prev) => {
      if (eventId && prev.some((item) => item.eventId === eventId)) {
        return prev;
      }
      return [
        ...prev,
        {
          eventId,
          timestamp: new Date().toISOString(),
          message,
          type,
        },
      ];
    });
  }, []);

  const refreshStatus = useCallback(async () => {
    if (!sessionId) return;
    try {
      const snap = await api.getStatus(sessionId);
      setStatus(snap.status);
      setResearchQuestion(snap.research_question);
      setTokensUsed(snap.tokens_used);
      setTokenBudget(snap.token_budget);
      setLoopCount(snap.loop_count);
      setRewriteCount(snap.rewrite_count);
      setMaxRewrites(snap.max_rewrites);
      setCoverageScore(snap.coverage_score);
      if (snap.error_message) {
        setErrorMessage(snap.error_message);
      }
      if (snap.pending_interrupt) {
        setPendingInterrupt(snap.pending_interrupt);
        if (snap.pending_interrupt.sources) {
          setSources(snap.pending_interrupt.sources);
        }
      } else {
        setPendingInterrupt(null);
      }
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Không thể tải trạng thái phiên");
    }
  }, [sessionId]);

  const handleEnvelope = useCallback(
    (env: WSEventEnvelope) => {
      if (env.event_id > 0) {
        if (env.event_id <= lastEventIdRef.current) {
          return;
        }
        lastEventIdRef.current = env.event_id;
      }

      const payload = env.payload || {};

      switch (env.type) {
        case "HEARTBEAT":
          break;

        case "PLAN_CREATED": {
          const planCount = Array.isArray(payload.plan) ? payload.plan.length : 0;
          setStatus("PLANNING");
          appendLog("agent", `Đã tạo kế hoạch gồm ${planCount} câu hỏi phụ.`, env.event_id);
          break;
        }

        case "WAITING_APPROVAL":
          setStatus("WAITING_PLAN_APPROVAL");
          setPendingInterrupt(payload as unknown as PendingInterrupt);
          appendLog("warning", "Cần bạn duyệt kế hoạch nghiên cứu (bước 1/3).", env.event_id);
          break;

        case "SEARCHING":
          setStatus("SEARCHING");
          appendLog("agent", "Đang tìm kiếm tài liệu học thuật và trang web...", env.event_id);
          break;

        case "PAPERS_FOUND": {
          const found = (payload.sources as SourceMetadata[] | undefined) || [];
          if (found.length > 0) {
            setSources((prev) => {
              const seen = new Set(prev.map((s) => s.source_id));
              const merged = [...prev];
              for (const item of found) {
                if (!seen.has(item.source_id)) {
                  merged.push(item);
                  seen.add(item.source_id);
                }
              }
              return merged;
            });
          }
          appendLog("info", `Tìm thấy ${found.length} nguồn ứng viên.`, env.event_id);
          break;
        }

        case "WAITING_SOURCE_CURATION":
          setStatus("WAITING_SOURCE_CURATION");
          setPendingInterrupt(payload as unknown as PendingInterrupt);
          if (Array.isArray(payload.sources)) {
            setSources(payload.sources as SourceMetadata[]);
          }
          appendLog("warning", "Cần bạn chọn nguồn để đọc sâu (bước 2/3).", env.event_id);
          break;

        case "READING":
          setStatus("READING");
          appendLog("agent", "Đã đọc và lập chỉ mục tài liệu đã chọn.", env.event_id);
          break;

        case "NODE_COMPLETED": {
          const node = String(payload.node || "");
          const nextStatus = payload.status as SessionStatus | undefined;
          if (nextStatus && !nextStatus.startsWith("WAITING_")) {
            setStatus(nextStatus);
          }
          appendLog("agent", `Hoàn tất bước: ${getGraphNodeDisplayName(node)}`, env.event_id);
          break;
        }

        case "TOKEN_USAGE":
          if (typeof payload.tokens_used === "number") setTokensUsed(payload.tokens_used);
          if (typeof payload.token_budget === "number") setTokenBudget(payload.token_budget);
          if (typeof payload.loop_count === "number") setLoopCount(payload.loop_count);
          if (typeof payload.rewrite_count === "number") setRewriteCount(payload.rewrite_count);
          break;

        case "WAITING_REPORT_APPROVAL":
          setStatus("WAITING_REPORT_APPROVAL");
          setPendingInterrupt(payload as unknown as PendingInterrupt);
          if (typeof payload.rewrite_count === "number") setRewriteCount(payload.rewrite_count);
          if (typeof payload.max_rewrites === "number") setMaxRewrites(payload.max_rewrites);
          appendLog("warning", "Cần bạn duyệt báo cáo nháp (bước 3/3).", env.event_id);
          break;

        case "RESEARCH_COMPLETED": {
          const terminal = (payload.status as SessionStatus) || "COMPLETED";
          setStatus(terminal);
          setPendingInterrupt(null);
          if (typeof payload.coverage_score === "number") setCoverageScore(payload.coverage_score);
          if (typeof payload.tokens_used === "number") setTokensUsed(payload.tokens_used);
          appendLog(
            terminal === "CANCELLED" ? "warning" : "info",
            terminal === "CANCELLED"
              ? "Phiên nghiên cứu đã bị hủy."
              : "Nghiên cứu hoàn tất, báo cáo đã sẵn sàng.",
            env.event_id
          );
          break;
        }

        case "ERROR": {
          const rawMsg = String(payload.message || "Đã xảy ra lỗi trong phiên nghiên cứu");
          const cleanMsg = parseGuardrailError(rawMsg).message || rawMsg;
          setStatus("FAILED");
          setPendingInterrupt(null);
          setErrorMessage(rawMsg);
          appendLog("error", cleanMsg, env.event_id);
          break;
        }

        default:
          break;
      }
    },
    [appendLog]
  );

  useEffect(() => {
    if (!sessionId) return;
    let cancelled = false;
    isUnmountedRef.current = false;
    lastEventIdRef.current = 0;

    void refreshStatus();

    let retryDelay = 1000;

    const connect = () => {
      if (cancelled || isUnmountedRef.current) return;
      const url = `${WS_BASE}/ws/${sessionId}?last_event_id=${lastEventIdRef.current}`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (cancelled || wsRef.current !== ws) {
          ws.close();
          return;
        }
        setIsConnected(true);
        retryDelay = 1000;
        appendLog("info", "Kết nối thời gian thực thành công.");
      };

      ws.onmessage = (event) => {
        if (cancelled || wsRef.current !== ws) return;
        try {
          const envelope: WSEventEnvelope = JSON.parse(event.data);
          handleEnvelope(envelope);
        } catch (err) {
          console.error("Failed to parse WS envelope:", err);
        }
      };

      ws.onclose = (event) => {
        if (cancelled || wsRef.current !== ws) return;
        setIsConnected(false);
        if (event.code === 4404) {
          setErrorMessage("Phiên nghiên cứu không tồn tại.");
          return;
        }
        if (!isUnmountedRef.current) {
          reconnectTimerRef.current = window.setTimeout(() => {
            retryDelay = Math.min(retryDelay * 1.5, 8000);
            connect();
          }, retryDelay);
        }
      };

      ws.onerror = () => {
        if (cancelled || wsRef.current !== ws) return;
        setIsConnected(false);
      };
    };

    connect();

    return () => {
      cancelled = true;
      isUnmountedRef.current = true;
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      const activeWs = wsRef.current;
      wsRef.current = null;
      activeWs?.close();
    };
  }, [sessionId, appendLog, handleEnvelope, refreshStatus]);

  const clearInterrupt = useCallback((expected?: PendingInterrupt | null) => {
    setPendingInterrupt((current) => {
      if (expected !== undefined && current !== expected) {
        return current;
      }
      return null;
    });
  }, []);

  return {
    isConnected,
    status,
    researchQuestion,
    currentStep: statusToStep(status),
    progress: statusToProgress(status),
    tokensUsed,
    tokenBudget,
    loopCount,
    rewriteCount,
    maxRewrites,
    coverageScore,
    sources,
    logs,
    pendingInterrupt,
    errorMessage,
    clearInterrupt,
    refreshStatus,
  };
}
