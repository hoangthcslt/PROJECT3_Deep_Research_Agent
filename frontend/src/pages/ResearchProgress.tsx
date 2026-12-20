/**
 * ResearchProgress Page — Screen 2: Real-time Progress, Token Budget & 3 HITL Modals (W5-3)
 *
 * Implements UC-03 (HITL 1 Plan Approval), UC-04 (Realtime Monitoring),
 * UC-12 (HITL 2 Source Curation), and UC-14 (HITL 3 Report Review & Rewrite).
 */

import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  FileText,
  GitCompare,
  History,
  Languages,
  Network,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react";
import { useResearchWebSocket } from "../hooks/useResearchWebSocket";
import { api } from "../services/api";
import type {
  DraftHistoryEntry,
  ReportLanguage,
  ResearchGoal,
  ResearchStep,
  ResearchSubQuestion,
  RewriteMode,
} from "../types/research";

const RESEARCH_GOAL_LABELS: Record<ResearchGoal, string> = {
  overview: "Nhập môn & Tổng quan",
  technical: "So sánh Kỹ thuật",
  critical: "Phản biện & Khoảng trống",
};

interface DiffLine {
  kind: "same" | "add" | "del";
  text: string;
}

/** Lightweight client-side LCS line diff (no external dependency). */
function computeLineDiff(beforeText: string, afterText: string): DiffLine[] {
  const a = beforeText.split("\n");
  const b = afterText.split("\n");
  const m = a.length;
  const n = b.length;

  // Guard for very large documents: simple positional fallback beyond 400 lines
  if (m * n > 160_000) {
    const out: DiffLine[] = [];
    const maxLen = Math.max(m, n);
    for (let i = 0; i < maxLen; i++) {
      if (i < m && i < n && a[i] === b[i]) {
        out.push({ kind: "same", text: a[i] });
      } else {
        if (i < m) out.push({ kind: "del", text: a[i] });
        if (i < n) out.push({ kind: "add", text: b[i] });
      }
    }
    return out;
  }

  const dp: number[][] = Array.from({ length: m + 1 }, () => new Array<number>(n + 1).fill(0));
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }

  const result: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      result.push({ kind: "same", text: a[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      result.push({ kind: "del", text: a[i] });
      i++;
    } else {
      result.push({ kind: "add", text: b[j] });
      j++;
    }
  }
  while (i < m) {
    result.push({ kind: "del", text: a[i++] });
  }
  while (j < n) {
    result.push({ kind: "add", text: b[j++] });
  }
  return result;
}

function detectClientLang(text: string): ReportLanguage {
  return /[ăâđêôơưàáạảãèéẹẻẽìíịỉĩòóọỏõùúụủũỳýỵỷỹ]/i.test(text) ? "vi" : "en";
}

const STEP_LABELS: Record<ResearchStep, string> = {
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

const PIPELINE_STEPS: ResearchStep[] = [
  "planning",
  "searching",
  "reading",
  "extracting",
  "reflecting",
  "synthesizing",
];

const REPORT_SECTION_OPTIONS = [
  "1. Tóm tắt Điều hành",
  "2. Bối cảnh & Cơ sở Lý thuyết",
  "3. Phân tích Chuyên sâu & Ma trận So sánh",
  "4. Hạn chế & Thảo luận mở",
];

export default function ResearchProgress() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate = useNavigate();

  const {
    isConnected,
    status,
    researchQuestion,
    currentStep,
    progress,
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
  } = useResearchWebSocket(sessionId ?? null);

  // ── HITL 1 state: editable plan & optional 1-shot replan ──
  const [editablePlan, setEditablePlan] = useState<ResearchSubQuestion[]>([]);
  const [showReplanBox, setShowReplanBox] = useState(false);
  const [replanFeedback, setReplanFeedback] = useState("");
  // ── HITL 2 state: selected source IDs ──
  const [selectedSourceIds, setSelectedSourceIds] = useState<string[]>([]);
  // ── HITL 3 state: rewrite feedback, sections, mode, version rollback, diff & bilingual ──
  const [showRewriteBox, setShowRewriteBox] = useState(false);
  const [rewriteFeedback, setRewriteFeedback] = useState("");
  const [rewriteSections, setRewriteSections] = useState<string[]>([]);
  const [rewriteMode, setRewriteMode] = useState<RewriteMode>("rewrite_only");
  const [viewingVersion, setViewingVersion] = useState<number | null>(null);
  const [showDiff, setShowDiff] = useState(false);
  const [activeDraftLang, setActiveDraftLang] = useState<ReportLanguage | null>(null);
  const [translatedDrafts, setTranslatedDrafts] = useState<
    Record<string, { markdown: string; warning?: string | null }>
  >({});
  const [isTranslating, setIsTranslating] = useState(false);
  const [translationWarning, setTranslationWarning] = useState<string | null>(null);
  // ── Submission feedback ──
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // Sync local modal editors whenever a new HITL interrupt or rewrite_count arrives
  useEffect(() => {
    setActionError(null);
    setShowRewriteBox(false);
    setRewriteFeedback("");
    setRewriteSections([]);
    setRewriteMode("rewrite_only");
    setViewingVersion(null);
    setShowDiff(false);
    setActiveDraftLang(null);
    setTranslationWarning(null);

    if (!pendingInterrupt) return;

    if (pendingInterrupt.type === "WAITING_PLAN_APPROVAL" && pendingInterrupt.plan) {
      setEditablePlan(pendingInterrupt.plan.map((sq) => ({ ...sq })));
      setShowReplanBox(false);
      setReplanFeedback("");
    } else if (pendingInterrupt.type === "WAITING_SOURCE_CURATION" && pendingInterrupt.sources) {
      setSelectedSourceIds(pendingInterrupt.sources.map((s) => s.source_id));
    }
  }, [pendingInterrupt, pendingInterrupt?.rewrite_count]);

  const tokenPercent = Math.min(100, Math.round((tokensUsed / Math.max(1, tokenBudget)) * 100));

  // ── HITL 1 Handlers ──
  const handlePlanResume = async (mode: "approve" | "modify" | "replan" | "cancel") => {
    if (!sessionId) return;
    const activeInterrupt = pendingInterrupt;
    setActionError(null);

    if (mode === "replan") {
      const trimmedFeedback = replanFeedback.trim();
      const usedReplans = activeInterrupt?.replan_count ?? 0;
      const limitReplans = activeInterrupt?.max_replans ?? 1;
      if (usedReplans >= limitReplans) {
        setActionError(`Đã dùng hết lượt đề xuất lại kế hoạch (${usedReplans}/${limitReplans}).`);
        return;
      }
      if (!trimmedFeedback) {
        setActionError("Vui lòng nhập ghi chú ngắn mô tả hướng bạn muốn AI đề xuất lại.");
        return;
      }
      setIsSubmitting(true);
      try {
        await api.resumeResearch(sessionId, { action: "replan", feedback: trimmedFeedback });
        setReplanFeedback("");
        setShowReplanBox(false);
        clearInterrupt(activeInterrupt);
      } catch (err) {
        setActionError(err instanceof Error ? err.message : "Yêu cầu lập lại kế hoạch thất bại.");
      } finally {
        setIsSubmitting(false);
      }
      return;
    }

    if (mode === "modify") {
      const cleaned = editablePlan.filter((sq) => sq.question.trim().length > 0);
      if (cleaned.length < 3 || cleaned.length > 5) {
        setActionError("Kế hoạch hợp lệ phải có từ 3 đến 5 câu hỏi phụ không rỗng.");
        return;
      }
      setIsSubmitting(true);
      try {
        await api.resumeResearch(sessionId, { action: "modify", plan: cleaned });
        clearInterrupt(activeInterrupt);
      } catch (err) {
        setActionError(err instanceof Error ? err.message : "Gửi chỉnh sửa thất bại.");
      } finally {
        setIsSubmitting(false);
      }
      return;
    }

    setIsSubmitting(true);
    try {
      await api.resumeResearch(sessionId, { action: mode });
      clearInterrupt(activeInterrupt);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Thao tác thất bại.");
    } finally {
      setIsSubmitting(false);
    }
  };

  // ── HITL 2 Handlers ──
  const toggleSource = (id: string) => {
    setSelectedSourceIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSourceCurationResume = async (mode: "approve" | "cancel") => {
    if (!sessionId) return;
    const activeInterrupt = pendingInterrupt;
    setActionError(null);

    const candidates = pendingInterrupt?.sources || [];
    if (mode === "approve" && candidates.length > 0 && selectedSourceIds.length === 0) {
      setActionError("Vui lòng chọn ít nhất 1 nguồn tài liệu để đọc sâu.");
      return;
    }

    setIsSubmitting(true);
    try {
      await api.resumeResearch(sessionId, {
        action: mode,
        approved_source_ids: mode === "approve" ? selectedSourceIds : undefined,
      });
      clearInterrupt(activeInterrupt);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Xác nhận nguồn thất bại.");
    } finally {
      setIsSubmitting(false);
    }
  };

  // ── HITL 3 Handlers ──
  const draftHistory: DraftHistoryEntry[] =
    pendingInterrupt?.type === "WAITING_REPORT_APPROVAL"
      ? pendingInterrupt.draft_history || []
      : [];
  const latestVersionIndex = draftHistory.length > 0 ? draftHistory.length - 1 : 0;
  const resolvedVersion =
    viewingVersion !== null && viewingVersion < draftHistory.length
      ? viewingVersion
      : latestVersionIndex;
  const activeHistoryEntry: DraftHistoryEntry | undefined = draftHistory.find(
    (entry) => entry.version === resolvedVersion
  );
  const baseDraftMarkdown =
    activeHistoryEntry?.markdown ?? pendingInterrupt?.report_draft ?? "Chưa có nội dung bản nháp.";
  const nativeDraftLang: ReportLanguage =
    activeHistoryEntry?.language ||
    pendingInterrupt?.report_language ||
    detectClientLang(baseDraftMarkdown);
  const effectiveDraftLang: ReportLanguage = activeDraftLang || nativeDraftLang;
  const translationKey = `v${resolvedVersion}_${effectiveDraftLang}`;
  const displayedDraftMarkdown =
    effectiveDraftLang !== nativeDraftLang && translatedDrafts[translationKey]
      ? translatedDrafts[translationKey].markdown
      : baseDraftMarkdown;

  const remainingTokens =
    pendingInterrupt?.remaining_tokens ?? Math.max(0, tokenBudget - tokensUsed);
  const canReSearch = remainingTokens >= 20_000;

  const handleDraftLanguageSwitch = async (targetLang: ReportLanguage) => {
    if (!sessionId || targetLang === effectiveDraftLang) return;
    setActionError(null);
    setTranslationWarning(null);

    if (targetLang === nativeDraftLang) {
      setActiveDraftLang(null);
      return;
    }

    const cacheKey = `v${resolvedVersion}_${targetLang}`;
    if (translatedDrafts[cacheKey]) {
      setActiveDraftLang(targetLang);
      setTranslationWarning(translatedDrafts[cacheKey].warning || null);
      return;
    }

    setIsTranslating(true);
    try {
      const res = await api.translateReport(sessionId, targetLang, resolvedVersion);
      setTranslatedDrafts((prev) => ({
        ...prev,
        [cacheKey]: { markdown: res.markdown_content, warning: res.warning },
      }));
      setActiveDraftLang(targetLang);
      setTranslationWarning(res.warning || null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Dịch báo cáo thất bại.");
    } finally {
      setIsTranslating(false);
    }
  };

  const handleReportReviewResume = async (mode: "approve" | "rewrite" | "cancel") => {
    if (!sessionId) return;
    const activeInterrupt = pendingInterrupt;
    setActionError(null);

    if (mode === "rewrite") {
      if (!rewriteFeedback.trim()) {
        setActionError("Vui lòng nhập phản hồi yêu cầu viết lại.");
        return;
      }
      if (rewriteCount >= maxRewrites) {
        setActionError(`Đã đạt giới hạn viết lại (${maxRewrites}/${maxRewrites}).`);
        return;
      }
      if (rewriteMode === "re_search" && !canReSearch) {
        setActionError(
          "Ngân sách token còn lại (< 20,000) không đủ để tìm thêm nguồn mới. Hãy chọn chỉ viết lại từ nguồn hiện có."
        );
        return;
      }
    }

    setIsSubmitting(true);
    try {
      await api.resumeResearch(sessionId, {
        action: mode,
        feedback: mode === "rewrite" ? rewriteFeedback.trim() : undefined,
        sections: mode === "rewrite" ? rewriteSections : undefined,
        rewrite_mode: mode === "rewrite" ? rewriteMode : undefined,
        selected_version:
          mode === "approve" && draftHistory.length > 0 ? resolvedVersion : undefined,
        selected_language:
          mode === "approve" && activeDraftLang ? activeDraftLang : undefined,
      });
      clearInterrupt(activeInterrupt);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Thao tác thất bại.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCancelSession = async () => {
    if (!sessionId) return;
    setIsSubmitting(true);
    try {
      await api.cancelResearch(sessionId);
      await refreshStatus();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Hủy phiên thất bại.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const isTerminal = status === "COMPLETED" || status === "FAILED" || status === "CANCELLED";

  return (
    <div className="research-progress-page">
      {/* Header */}
      <header className="progress-header">
        <div className="progress-title">
          <span className={`status-dot ${isConnected ? "connected" : "disconnected"}`} />
          <div>
            <h2>{researchQuestion || "Đang khảo sát tài liệu khoa học..."}</h2>
            <div className="status-meta-row">
              <span className={`status-pill status-${status.toLowerCase()}`}>{status}</span>
              <span className="meta-chip">Vòng lặp: {loopCount}/3</span>
              <span className="meta-chip">Viết lại: {rewriteCount}/{maxRewrites}</span>
              {coverageScore > 0 && (
                <span className="meta-chip">Độ phủ: {(coverageScore * 100).toFixed(0)}%</span>
              )}
            </div>
          </div>
        </div>

        <div className="header-actions">
          {status === "COMPLETED" && sessionId && (
            <>
              <button
                className="btn-primary-sm"
                onClick={() => navigate(`/report/${sessionId}`)}
              >
                <FileText size={15} /> Xem báo cáo
              </button>
              <Link to={`/graph/${sessionId}`} className="btn-secondary-sm">
                <Network size={15} /> Đồ thị tri thức
              </Link>
            </>
          )}
          {!isTerminal && (
            <button
              className="btn-danger-sm"
              onClick={handleCancelSession}
              disabled={isSubmitting}
            >
              <XCircle size={15} /> Hủy phiên
            </button>
          )}
        </div>
      </header>

      {/* Token Budget Bar */}
      <div className="budget-panel">
        <div className="budget-header">
          <span>
            <Cpu size={14} /> Ngân sách Token phiên
          </span>
          <span>
            {tokensUsed.toLocaleString()} / {tokenBudget.toLocaleString()} tokens ({tokenPercent}%)
          </span>
        </div>
        <div className="budget-bar-track">
          <div
            className={`budget-bar-fill ${tokenPercent >= 85 ? "danger" : tokenPercent >= 60 ? "warn" : ""}`}
            style={{ width: `${tokenPercent}%` }}
          />
        </div>
      </div>

      {/* Pipeline Stepper */}
      <div className="pipeline-stepper">
        {PIPELINE_STEPS.map((step, i) => {
          const stepIndex =
            currentStep === "done"
              ? PIPELINE_STEPS.length
              : PIPELINE_STEPS.indexOf(currentStep);
          const isActive = step === currentStep;
          const isCompleted = i < stepIndex;

          return (
            <div
              key={step}
              className={`step ${isActive ? "active" : ""} ${isCompleted ? "completed" : ""}`}
            >
              <div className="step-indicator">{isCompleted ? "✔" : i + 1}</div>
              <span className="step-label">{STEP_LABELS[step]}</span>
            </div>
          );
        })}
      </div>

      {/* Overall Progress Bar */}
      <div className="progress-bar-container">
        <div className="progress-bar" style={{ width: `${progress}%` }} />
        <span className="progress-text">{progress}%</span>
      </div>

      {/* Error / Terminal Banner */}
      {(errorMessage || status === "FAILED" || status === "CANCELLED") && (
        <div className="error-message">
          <AlertTriangle size={16} />{" "}
          {errorMessage || (status === "CANCELLED" ? "Phiên đã bị hủy bởi người dùng." : "Phiên thất bại.")}
        </div>
      )}

      {status === "COMPLETED" && sessionId && (
        <div className="success-banner">
          <CheckCircle2 size={18} />
          <span>Khảo sát đã hoàn tất và qua kiểm định trích dẫn!</span>
          <button className="btn-primary-sm" onClick={() => navigate(`/report/${sessionId}`)}>
            Mở báo cáo chi tiết →
          </button>
        </div>
      )}

      {/* Main Content: Live Feed + Discovered Sources */}
      <div className="progress-content">
        <div className="activity-feed">
          <h3>📝 Nhật ký thời gian thực</h3>
          <div className="feed-scroll">
            {logs.length === 0 ? (
              <p className="placeholder-text">Đang chờ sự kiện từ LangGraph...</p>
            ) : (
              logs.map((log, i) => (
                <div key={log.eventId ? `evt-${log.eventId}` : `local-${i}`} className={`log-entry log-${log.type}`}>
                  <span className="log-time">
                    {new Date(log.timestamp).toLocaleTimeString()}
                  </span>
                  <span className="log-message">{log.message}</span>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="sources-panel">
          <h3>📚 Nguồn tài liệu ({sources.length})</h3>
          <div className="sources-scroll">
            {sources.length === 0 ? (
              <p className="placeholder-text">
                Các bài báo học thuật và trang web sẽ xuất hiện sau bước tìm kiếm...
              </p>
            ) : (
              sources.map((src) => {
                const tier = src.tier ?? src.credibility_tier ?? 2;
                return (
                  <div key={src.source_id} className="source-card-mini">
                    <div className="source-card-top">
                      <span className="ref-badge">{src.source_id}</span>
                      <span className={`tier-badge tier-${tier}`}>Tier {tier}</span>
                      {src.year && <span className="meta-muted">{src.year}</span>}
                      {typeof src.citation_count === "number" && (
                        <span className="meta-muted">{src.citation_count} trích dẫn</span>
                      )}
                    </div>
                    <div className="source-card-title">{src.title}</div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* ═══════════════════════════════════════════════
          MODAL 1 (HITL 1): Plan Approval & Editor (UC-03)
          ═══════════════════════════════════════════════ */}
      {pendingInterrupt?.type === "WAITING_PLAN_APPROVAL" && (
        <div className="hitl-modal-overlay" role="dialog" aria-label="Phê duyệt kế hoạch nghiên cứu">
          <div className="hitl-modal hitl-modal-lg">
            <h3>📋 HITL 1 — Phê duyệt & Hiệu chỉnh Kế hoạch</h3>
            <p className="modal-subtitle">
              {pendingInterrupt.message ||
                "Xem xét, thêm/xóa hoặc sửa các câu hỏi phụ (từ 3 đến 5 câu hỏi) trước khi tìm kiếm."}
            </p>

            {/* Scope warning banner (STRICT_IT_DOMAIN=false & out_of_domain) */}
            {pendingInterrupt.scope_warning && (
              <div className="scope-warning-banner" role="alert">
                <AlertTriangle size={16} />
                <div>
                  <strong>Cảnh báo phạm vi lĩnh vực:</strong> {pendingInterrupt.scope_warning}
                </div>
              </div>
            )}

            {/* Domain, Research Goal & Normalized Topic metadata */}
            {(pendingInterrupt.domain ||
              pendingInterrupt.research_goal ||
              pendingInterrupt.normalized_topic) && (
              <div className="plan-meta-section">
                <div className="plan-meta-badges">
                  {pendingInterrupt.domain && (
                    <span className="meta-chip meta-chip-accent">
                      Lĩnh vực: <strong>{pendingInterrupt.domain}</strong>
                    </span>
                  )}
                  {pendingInterrupt.research_goal && (
                    <span className="meta-chip">
                      Mục tiêu:{" "}
                      <strong>
                        {RESEARCH_GOAL_LABELS[pendingInterrupt.research_goal] ||
                          pendingInterrupt.research_goal}
                      </strong>
                    </span>
                  )}
                </div>
                {pendingInterrupt.normalized_topic &&
                  pendingInterrupt.normalized_topic.trim() !== researchQuestion.trim() && (
                    <div className="plan-normalized-topic">
                      <span className="meta-muted">Chủ đề chuẩn hóa:</span>{" "}
                      <strong>{pendingInterrupt.normalized_topic}</strong>
                    </div>
                  )}
              </div>
            )}

            <div className="plan-editor-list">
              {editablePlan.map((sq, idx) => (
                <div key={sq.id || idx} className="plan-editor-item">
                  <div className="plan-editor-row">
                    <span className="plan-idx">{idx + 1}.</span>
                    <input
                      type="text"
                      value={sq.question}
                      onChange={(e) => {
                        const next = [...editablePlan];
                        next[idx] = { ...next[idx], question: e.target.value };
                        setEditablePlan(next);
                      }}
                      placeholder="Câu hỏi phụ bằng tiếng Anh học thuật..."
                    />
                    <select
                      value={sq.target_source}
                      onChange={(e) => {
                        const next = [...editablePlan];
                        next[idx] = {
                          ...next[idx],
                          target_source: e.target.value as "academic" | "web",
                        };
                        setEditablePlan(next);
                      }}
                    >
                      <option value="academic">Academic</option>
                      <option value="web">Web</option>
                    </select>
                    <button
                      type="button"
                      className="btn-icon-danger"
                      disabled={editablePlan.length <= 3}
                      onClick={() =>
                        setEditablePlan(editablePlan.filter((_, j) => j !== idx))
                      }
                      title="Xóa câu hỏi"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                  {sq.rationale && sq.rationale.trim() && (
                    <div className="plan-rationale">💡 Mục đích: {sq.rationale}</div>
                  )}
                </div>
              ))}
            </div>

            {editablePlan.length < 5 && (
              <button
                type="button"
                className="btn-add-url"
                onClick={() =>
                  setEditablePlan([
                    ...editablePlan,
                    {
                      id: `sq_${editablePlan.length + 1}`,
                      question: "",
                      target_source: "academic",
                      status: "pending",
                      rationale: "",
                    },
                  ])
                }
              >
                <Plus size={14} /> Thêm câu hỏi phụ ({editablePlan.length}/5)
              </button>
            )}

            {/* Beginner-friendly collapsible 1-shot AI Replan box */}
            {(() => {
              const usedReplans = pendingInterrupt.replan_count ?? 0;
              const maxReplans = pendingInterrupt.max_replans ?? 1;
              const replanExhausted = usedReplans >= maxReplans;
              return (
                <div className="replan-panel">
                  <button
                    type="button"
                    className="replan-toggle-btn"
                    disabled={replanExhausted || isSubmitting}
                    onClick={() => setShowReplanBox((prev) => !prev)}
                  >
                    <Sparkles size={14} />
                    <span>
                      Chưa rõ cách sửa? Nhờ AI đề xuất lại theo hướng khác (tối đa {maxReplans} lần)
                      {replanExhausted ? ` — Đã dùng ${usedReplans}/${maxReplans}` : ""}
                    </span>
                    {!replanExhausted &&
                      (showReplanBox ? <ChevronUp size={14} /> : <ChevronDown size={14} />)}
                  </button>

                  {showReplanBox && !replanExhausted && (
                    <div className="replan-body">
                      <textarea
                        rows={2}
                        value={replanFeedback}
                        onChange={(e) => setReplanFeedback(e.target.value)}
                        placeholder="Ví dụ: Tập trung nhiều hơn vào ứng dụng thực tế tại doanh nghiệp và giảm bớt phần toán lý thuyết..."
                        className="query-textarea replan-textarea"
                      />
                      <button
                        type="button"
                        className="btn-secondary-sm"
                        disabled={isSubmitting}
                        onClick={() => handlePlanResume("replan")}
                      >
                        <RefreshCw size={14} /> Đề xuất lại kế hoạch ({usedReplans}/{maxReplans})
                      </button>
                    </div>
                  )}
                </div>
              );
            })()}

            {actionError && <div className="error-message">{actionError}</div>}

            <div className="hitl-actions">
              <button
                className="btn-approve"
                disabled={isSubmitting}
                onClick={() => handlePlanResume("approve")}
              >
                ✅ Phê duyệt nguyên bản
              </button>
              <button
                className="btn-modify"
                disabled={isSubmitting}
                onClick={() => handlePlanResume("modify")}
              >
                ✏️ Lưu chỉnh sửa & Tiếp tục
              </button>
              <button
                className="btn-danger-sm"
                disabled={isSubmitting}
                onClick={() => handlePlanResume("cancel")}
              >
                Hủy
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ═══════════════════════════════════════════════
          MODAL 2 (HITL 2): Source Curation (UC-12)
          ═══════════════════════════════════════════════ */}
      {pendingInterrupt?.type === "WAITING_SOURCE_CURATION" && (
        <div className="hitl-modal-overlay" role="dialog" aria-label="Tuyển chọn nguồn tài liệu">
          <div className="hitl-modal hitl-modal-lg">
            <h3>🔍 HITL 2 — Tuyển chọn Nguồn tài liệu</h3>
            <p className="modal-subtitle">
              {pendingInterrupt.message ||
                "Chọn các nguồn đáng tin cậy để agent đọc sâu và lập chỉ mục Qdrant."}
            </p>

            <div className="curation-toolbar">
              <span>
                Đã chọn: <strong>{selectedSourceIds.length}</strong> /{" "}
                {(pendingInterrupt.sources || []).length} nguồn
              </span>
              <div className="curation-quick-btns">
                <button
                  type="button"
                  className="btn-secondary-sm"
                  onClick={() =>
                    setSelectedSourceIds(
                      (pendingInterrupt.sources || []).map((s) => s.source_id)
                    )
                  }
                >
                  Chọn tất cả
                </button>
                <button
                  type="button"
                  className="btn-secondary-sm"
                  onClick={() => setSelectedSourceIds([])}
                >
                  Bỏ chọn tất cả
                </button>
              </div>
            </div>

            <div className="curation-list">
              {(pendingInterrupt.sources || []).map((src) => {
                const checked = selectedSourceIds.includes(src.source_id);
                const tier = src.tier ?? src.credibility_tier ?? 2;
                return (
                  <label
                    key={src.source_id}
                    className={`curation-item ${checked ? "selected" : ""}`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleSource(src.source_id)}
                    />
                    <div className="curation-item-body">
                      <div className="source-card-top">
                        <span className="ref-badge">{src.source_id}</span>
                        <span className={`tier-badge tier-${tier}`}>Tier {tier}</span>
                        <span className="meta-muted">{src.source_type}</span>
                        {src.year && <span className="meta-muted">{src.year}</span>}
                        {typeof src.citation_count === "number" && (
                          <span className="meta-muted">{src.citation_count} citations</span>
                        )}
                      </div>
                      <div className="source-card-title">{src.title}</div>
                      {src.content_snippet && (
                        <p className="curation-snippet">
                          {src.content_snippet.slice(0, 180)}...
                        </p>
                      )}
                    </div>
                  </label>
                );
              })}
            </div>

            {actionError && <div className="error-message">{actionError}</div>}

            <div className="hitl-actions">
              <button
                className="btn-approve"
                disabled={isSubmitting}
                onClick={() => handleSourceCurationResume("approve")}
              >
                ✅ Xác nhận đọc sâu ({selectedSourceIds.length} nguồn)
              </button>
              <button
                className="btn-danger-sm"
                disabled={isSubmitting}
                onClick={() => handleSourceCurationResume("cancel")}
              >
                Hủy phiên
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ═══════════════════════════════════════════════
          MODAL 3 (HITL 3): Report Review & Rewrite (UC-14, v1.1 P4)
          ═══════════════════════════════════════════════ */}
      {pendingInterrupt?.type === "WAITING_REPORT_APPROVAL" && (
        <div className="hitl-modal-overlay" role="dialog" aria-label="Duyệt báo cáo nháp">
          <div className="hitl-modal hitl-modal-xl">
            <div className="modal-header-row">
              <h3>📝 HITL 3 — Duyệt Bản nháp Báo cáo</h3>
              <span className="meta-chip">
                Lượt viết lại: {pendingInterrupt.rewrite_count ?? rewriteCount} /{" "}
                {pendingInterrupt.max_rewrites ?? maxRewrites}
              </span>
            </div>

            {/* Audit Summary Bar (v1.1 P4 — Mục 6) */}
            {(() => {
              const activeAudit = activeHistoryEntry?.citation_audit || pendingInterrupt.citation_audit || {};
              const activeCov =
                typeof activeHistoryEntry?.coverage_score === "number"
                  ? activeHistoryEntry.coverage_score
                  : (pendingInterrupt.coverage_score ?? coverageScore);
              const validCount = activeAudit.valid_citations_count ?? activeAudit.total_citations ?? 0;
              const deadCount = activeAudit.dead_link_source_ids?.length ?? 0;
              const prunedCount = activeAudit.uncited_claim_sentences_pruned ?? 0;
              return (
                <div className="audit-summary-bar" aria-label="Chỉ số kiểm định báo cáo">
                  <span className="audit-item">
                    <ShieldCheck size={14} /> Độ phủ: <strong>{Math.round(activeCov * 100)}%</strong>
                  </span>
                  <span className="audit-item">
                    Trích dẫn hợp lệ: <strong>{validCount}</strong>
                  </span>
                  <span className="audit-item">
                    Link hỏng đã lọc: <strong>{deadCount}</strong>
                  </span>
                  <span className="audit-item">
                    Câu thiếu nguồn đã xử lý: <strong>{prunedCount}</strong>
                  </span>
                </div>
              );
            })()}

            {(pendingInterrupt.rewrite_warning || translationWarning) && (
              <div className="scope-warning-banner" role="alert">
                <AlertTriangle size={16} />
                <div>{pendingInterrupt.rewrite_warning || translationWarning}</div>
              </div>
            )}

            {/* Version Switcher, Diff Toggle & Bilingual Switcher */}
            <div className="hitl3-toolbar">
              {draftHistory.length > 0 && (
                <div className="version-tabs">
                  <History size={14} />
                  {draftHistory.map((entry) => (
                    <button
                      key={entry.version}
                      type="button"
                      className={`version-pill ${resolvedVersion === entry.version ? "active" : ""}`}
                      onClick={() => {
                        setViewingVersion(entry.version);
                        setActiveDraftLang(null);
                        setTranslationWarning(null);
                        if (entry.version === 0) setShowDiff(false);
                      }}
                    >
                      {entry.version === 0 ? "Bản gốc v0" : `Bản sửa v${entry.version}`}
                    </button>
                  ))}
                  {resolvedVersion > 0 && (
                    <button
                      type="button"
                      className={`version-pill diff-toggle ${showDiff ? "active" : ""}`}
                      onClick={() => setShowDiff((prev) => !prev)}
                    >
                      <GitCompare size={13} /> Xem thay đổi so với bản trước
                    </button>
                  )}
                </div>
              )}

              <div className="bilingual-switcher">
                <Languages size={14} />
                <button
                  type="button"
                  className={`lang-mini-btn ${effectiveDraftLang === "vi" ? "active" : ""}`}
                  disabled={isTranslating || isSubmitting}
                  onClick={() => handleDraftLanguageSwitch("vi")}
                >
                  🇻🇳 Tiếng Việt
                </button>
                <button
                  type="button"
                  className={`lang-mini-btn ${effectiveDraftLang === "en" ? "active" : ""}`}
                  disabled={isTranslating || isSubmitting}
                  onClick={() => handleDraftLanguageSwitch("en")}
                >
                  🇬🇧 English
                </button>
              </div>
            </div>

            {isTranslating && (
              <div className="translating-banner">
                ⏳ Đang dịch báo cáo & kiểm định trích dẫn...
              </div>
            )}

            <div className="draft-preview-box markdown-body">
              {showDiff && resolvedVersion > 0 ? (
                <div className="diff-view">
                  {computeLineDiff(
                    draftHistory.find((e) => e.version === resolvedVersion - 1)?.markdown || "",
                    displayedDraftMarkdown
                  ).map((line, i) => (
                    <div key={i} className={`diff-line diff-${line.kind}`}>
                      <span className="diff-marker">
                        {line.kind === "add" ? "+" : line.kind === "del" ? "-" : " "}
                      </span>
                      <span>{line.text || "\u00A0"}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {displayedDraftMarkdown}
                </ReactMarkdown>
              )}
            </div>

            {showRewriteBox && (
              <div className="rewrite-box">
                <div className="rewrite-mode-row">
                  <label className={`rewrite-mode-option ${rewriteMode === "rewrite_only" ? "active" : ""}`}>
                    <input
                      type="radio"
                      name="rewrite-mode"
                      checked={rewriteMode === "rewrite_only"}
                      onChange={() => setRewriteMode("rewrite_only")}
                    />
                    <span>✍️ Chỉ viết lại từ nguồn hiện có</span>
                  </label>
                  <label
                    className={`rewrite-mode-option ${rewriteMode === "re_search" ? "active" : ""} ${!canReSearch ? "disabled" : ""}`}
                    title={
                      canReSearch
                        ? "Thực hiện tối đa 1 vòng tìm kiếm mục tiêu (<= 2 truy vấn, <= 3 nguồn mới)"
                        : `Cần tối thiểu 20,000 token còn lại (hiện còn ${remainingTokens.toLocaleString()} tokens)`
                    }
                  >
                    <input
                      type="radio"
                      name="rewrite-mode"
                      disabled={!canReSearch}
                      checked={rewriteMode === "re_search"}
                      onChange={() => setRewriteMode("re_search")}
                    />
                    <span>🔎 Tìm thêm nguồn mới & bổ sung vào báo cáo</span>
                  </label>
                </div>

                <label>Chọn phần cần viết lại (tùy chọn — để trống để sửa tổng thể; Mục 5 tự đồng bộ):</label>
                <div className="section-checkboxes">
                  {REPORT_SECTION_OPTIONS.map((sec) => (
                    <label key={sec} className="section-chip">
                      <input
                        type="checkbox"
                        checked={rewriteSections.includes(sec)}
                        onChange={() =>
                          setRewriteSections((prev) =>
                            prev.includes(sec) ? prev.filter((s) => s !== sec) : [...prev, sec]
                          )
                        }
                      />
                      <span>{sec}</span>
                    </label>
                  ))}
                </div>
                <textarea
                  rows={3}
                  value={rewriteFeedback}
                  onChange={(e) => setRewriteFeedback(e.target.value)}
                  placeholder="Nhập phản hồi cụ thể (ví dụ: Bổ sung ma trận so sánh độ trễ và giải thích rõ cơ chế checkpoint)..."
                  className="query-textarea"
                />
              </div>
            )}

            {actionError && <div className="error-message">{actionError}</div>}

            <div className="hitl-actions">
              <button
                className="btn-approve"
                disabled={isSubmitting || isTranslating}
                onClick={() => handleReportReviewResume("approve")}
              >
                ✅ Phê duyệt & Xuất bản
                {draftHistory.length > 1 && resolvedVersion !== latestVersionIndex
                  ? ` (v${resolvedVersion})`
                  : ""}
              </button>

              {!showRewriteBox ? (
                <button
                  className="btn-modify"
                  disabled={
                    isSubmitting ||
                    isTranslating ||
                    (pendingInterrupt.rewrite_count ?? rewriteCount) >=
                      (pendingInterrupt.max_rewrites ?? maxRewrites)
                  }
                  onClick={() => setShowRewriteBox(true)}
                >
                  <RefreshCw size={14} /> Yêu cầu viết lại
                </button>
              ) : (
                <button
                  className="btn-modify"
                  disabled={isSubmitting || isTranslating}
                  onClick={() => handleReportReviewResume("rewrite")}
                >
                  <RefreshCw size={14} /> Gửi yêu cầu viết lại
                </button>
              )}

              <button
                className="btn-danger-sm"
                disabled={isSubmitting || isTranslating}
                onClick={() => handleReportReviewResume("cancel")}
              >
                Hủy phiên
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
