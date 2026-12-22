/**
 * ResearchProgress Page — Screen 2: Real-time Progress, Token Budget & 3 Unified HITL Sheets
 *
 * Implements UC-03 (HITL 1 Plan Approval), UC-04 (Realtime Monitoring),
 * UC-12 (HITL 2 Source Curation), and UC-14 (HITL 3 Report Review & Rewrite).
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  CircleDot,
  Clock,
  FileText,
  Network,
  Play,
  RotateCcw,
  UploadCloud,
  UserCheck,
} from "lucide-react";
import { Badge, Button, Icon, Panel, Stepper } from "../components/ui";
import {
  PlanApprovalSheet,
  ReportReviewSheet,
  SourceCurationSheet,
} from "../components/hitl";
import { useResearchWebSocket } from "../hooks/useResearchWebSocket";
import { api } from "../services/api";
import type {
  LogEntry,
  ReportLanguage,
  ResearchSubQuestion,
  RewriteMode,
} from "../types/research";
import {
  extractDomain,
  formatTime24,
  getSessionStatusMeta,
  getSourceTypeLabel,
  getTierMeta,
  PIPELINE_STEPS,
  STEP_LABELS,
} from "../utils/labels";
import {
  loadLastResearchDraft,
  parseGuardrailError,
  type ResearchInputLocationState,
} from "../utils/researchDraft";

const STEPPER_ITEMS = PIPELINE_STEPS.map((id) => ({
  id,
  label: STEP_LABELS[id],
}));

function loadSavedApprovedIds(sessionId: string | undefined): string[] {
  if (!sessionId || typeof window === "undefined") return [];
  try {
    const raw = window.sessionStorage.getItem(`mowsis:approved-sources:${sessionId}`);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function classifyLogEntry(log: LogEntry): "hitl" | "error" | "warning" | "normal" {
  if (log.type === "error") return "error";
  if (log.message.includes("Cần bạn")) return "hitl";
  if (log.type === "warning") return "warning";
  return "normal";
}

export default function ResearchProgress() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate = useNavigate();

  const {
    isConnected,
    status,
    researchQuestion,
    currentStep,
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

  const feedScrollRef = useRef<HTMLDivElement | null>(null);

  const [approvedSourceIds, setApprovedSourceIds] = useState<string[]>(() =>
    loadSavedApprovedIds(sessionId)
  );
  const [translatedDrafts, setTranslatedDrafts] = useState<
    Record<string, { markdown: string; warning?: string | null }>
  >({});
  const [isTranslating, setIsTranslating] = useState(false);
  const [translationWarning, setTranslationWarning] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    const el = feedScrollRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [logs.length]);

  const tokenPercent = Math.min(100, Math.round((tokensUsed / Math.max(1, tokenBudget)) * 100));
  const tokenLevelClass = tokenPercent > 90 ? "is-danger" : tokenPercent > 70 ? "is-warn" : "";

  const approvedSet = useMemo(() => {
    const next = new Set(approvedSourceIds);
    for (const s of sources) {
      if (s.approved) next.add(s.source_id);
    }
    return next;
  }, [approvedSourceIds, sources]);

  const orderedSources = useMemo(() => {
    return [...sources].sort((a, b) => {
      const aSelected = approvedSet.has(a.source_id) ? 0 : 1;
      const bSelected = approvedSet.has(b.source_id) ? 0 : 1;
      return aSelected - bSelected;
    });
  }, [sources, approvedSet]);

  const approvedVisibleCount = useMemo(
    () => sources.filter((s) => approvedSet.has(s.source_id)).length,
    [sources, approvedSet]
  );

  // ── HITL 1 Handlers ──
  const handlePlanApprove = async () => {
    if (!sessionId) return;
    const activeInterrupt = pendingInterrupt;
    setActionError(null);
    setIsSubmitting(true);
    try {
      await api.resumeResearch(sessionId, { action: "approve" });
      clearInterrupt(activeInterrupt);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Thao tác thất bại.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handlePlanModify = async (plan: ResearchSubQuestion[]) => {
    if (!sessionId) return;
    const activeInterrupt = pendingInterrupt;
    setActionError(null);
    const cleaned = plan.filter((sq) => sq.question.trim().length > 0);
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
  };

  const handlePlanReplan = async (feedback: string) => {
    if (!sessionId) return;
    const activeInterrupt = pendingInterrupt;
    setActionError(null);
    const trimmedFeedback = feedback.trim();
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
      clearInterrupt(activeInterrupt);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Yêu cầu lập lại kế hoạch thất bại.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleInterruptCancel = async () => {
    if (!sessionId) return;
    const activeInterrupt = pendingInterrupt;
    setActionError(null);
    setIsSubmitting(true);
    try {
      await api.resumeResearch(sessionId, { action: "cancel" });
      clearInterrupt(activeInterrupt);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Hủy phiên thất bại.");
    } finally {
      setIsSubmitting(false);
    }
  };

  // ── HITL 2 Handlers ──
  const handleSourceCurationApprove = async (selectedIds: string[]) => {
    if (!sessionId) return;
    const activeInterrupt = pendingInterrupt;
    setActionError(null);
    const candidates = pendingInterrupt?.sources || [];
    if (candidates.length > 0 && selectedIds.length === 0) {
      setActionError("Vui lòng chọn ít nhất 1 nguồn tài liệu để đọc sâu.");
      return;
    }
    setIsSubmitting(true);
    try {
      await api.resumeResearch(sessionId, {
        action: "approve",
        approved_source_ids: selectedIds,
      });
      setApprovedSourceIds(selectedIds);
      try {
        window.sessionStorage.setItem(
          `mowsis:approved-sources:${sessionId}`,
          JSON.stringify(selectedIds)
        );
      } catch {
        // Ignore storage quota errors
      }
      clearInterrupt(activeInterrupt);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Xác nhận nguồn thất bại.");
    } finally {
      setIsSubmitting(false);
    }
  };

  // ── HITL 3 Handlers ──
  const handleDraftLanguageSwitch = async (
    targetLang: ReportLanguage,
    resolvedVersion: number,
    nativeLang: ReportLanguage,
    setActiveLang: (lang: ReportLanguage | null) => void
  ) => {
    if (!sessionId) return;
    setActionError(null);
    setTranslationWarning(null);

    if (targetLang === nativeLang) {
      setActiveLang(null);
      return;
    }

    const cacheKey = `v${resolvedVersion}_${targetLang}`;
    if (translatedDrafts[cacheKey]) {
      setActiveLang(targetLang);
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
      setActiveLang(targetLang);
      setTranslationWarning(res.warning || null);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Dịch báo cáo thất bại.");
    } finally {
      setIsTranslating(false);
    }
  };

  const handleReportApprove = async (options: {
    selectedVersion?: number;
    selectedLanguage?: ReportLanguage;
  }) => {
    if (!sessionId) return;
    const activeInterrupt = pendingInterrupt;
    setActionError(null);
    setIsSubmitting(true);
    try {
      await api.resumeResearch(sessionId, {
        action: "approve",
        selected_version: options.selectedVersion,
        selected_language: options.selectedLanguage,
      });
      clearInterrupt(activeInterrupt);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Phê duyệt báo cáo thất bại.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReportRewrite = async (options: {
    feedback: string;
    sections: string[];
    rewriteMode: RewriteMode;
    canReSearch: boolean;
  }) => {
    if (!sessionId) return;
    const activeInterrupt = pendingInterrupt;
    setActionError(null);

    if (!options.feedback.trim()) {
      setActionError("Vui lòng nhập phản hồi yêu cầu viết lại.");
      return;
    }
    const currentRewrites = pendingInterrupt?.rewrite_count ?? rewriteCount;
    const maxLimit = pendingInterrupt?.max_rewrites ?? maxRewrites;
    if (currentRewrites >= maxLimit) {
      setActionError(`Đã đạt giới hạn viết lại (${maxLimit}/${maxLimit}).`);
      return;
    }
    if (options.rewriteMode === "re_search" && !options.canReSearch) {
      setActionError(
        "Ngân sách token còn lại (< 20,000) không đủ để tìm thêm nguồn mới. Hãy chọn chỉ viết lại từ nguồn hiện có."
      );
      return;
    }

    setIsSubmitting(true);
    try {
      await api.resumeResearch(sessionId, {
        action: "rewrite",
        feedback: options.feedback.trim(),
        sections: options.sections,
        rewrite_mode: options.rewriteMode,
      });
      setTranslationWarning(null);
      clearInterrupt(activeInterrupt);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Gửi yêu cầu viết lại thất bại.");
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

  const parsedError = useMemo(() => parseGuardrailError(errorMessage), [errorMessage]);

  const handleReturnToReuploadPdf = () => {
    const state: ResearchInputLocationState = {
      restoreDraft: true,
      openAdvanced: true,
      notice:
        parsedError.message ||
        "Tệp PDF trước đó không phù hợp với đề tài. Vui lòng chọn tệp PDF khác rồi bắt đầu lại.",
    };
    navigate("/", { state });
  };

  const handleReturnToEditTopic = () => {
    const state: ResearchInputLocationState = {
      restoreDraft: true,
      openAdvanced: false,
      notice: parsedError.message || undefined,
    };
    navigate("/", { state });
  };

  const handleContinueWithoutPdf = async () => {
    const saved = loadLastResearchDraft();
    const fallbackQuestion = (saved?.question || researchQuestion || "").trim();
    if (fallbackQuestion.length < 5) {
      handleReturnToReuploadPdf();
      return;
    }

    setActionError(null);
    setIsSubmitting(true);
    try {
      const parsedFrom = saved?.yearFrom.trim() ? Number(saved.yearFrom) : null;
      const parsedTo = saved?.yearTo.trim() ? Number(saved.yearTo) : null;
      const response = await api.startResearch({
        question: fallbackQuestion,
        depth: saved?.depth ?? "standard",
        year_from: parsedFrom,
        year_to: parsedTo,
        urls: (saved?.urls ?? []).map((u) => u.trim()).filter(Boolean),
        uploaded_file_ids: [],
        research_goal: saved?.researchGoal ?? "technical",
        auto_approve_plan: saved?.autoApprovePlan ?? false,
        output_language: saved?.outputLanguage ?? "auto",
      });
      navigate(`/research/${response.session_id}`);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Không thể khởi tạo phiên mới.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const isTerminal = status === "COMPLETED" || status === "FAILED" || status === "CANCELLED";
  const statusMeta = getSessionStatusMeta(status);
  const isReadingPhase =
    status === "READING" || status === "EXTRACTING" || status === "REFLECTING";
  const sourcesSubtitle =
    approvedVisibleCount > 0
      ? `${approvedVisibleCount} đã chọn đọc, ${sources.length} ứng viên`
      : sources.length > 0
        ? `${sources.length} ứng viên`
        : "Đang chờ kết quả";

  // Stable key resets sheet-local state cleanly whenever a new interrupt or rewrite arrives
  const interruptKey = pendingInterrupt
    ? `${pendingInterrupt.type}-${pendingInterrupt.replan_count ?? 0}-${pendingInterrupt.rewrite_count ?? 0}-${pendingInterrupt.sources?.length ?? 0}`
    : "none";

  return (
    <div className="mws-progress-page">
      {/* Compact Header + Slim Token Budget + 6-Step Stepper */}
      <header className="mws-progress-head">
        <div className="mws-progress-head-top">
          <div className="mws-progress-title-block">
            <h1 className="mws-progress-title">
              {researchQuestion || "Đang khảo sát tài liệu khoa học"}
            </h1>
            <div className="status-meta-row mws-progress-meta-row">
              <Badge
                tone={statusMeta.tone}
                pill
                dot
                pulsing={Boolean(statusMeta.isRunning)}
                className="status-pill"
                data-status={status}
              >
                {statusMeta.label}
              </Badge>
              <Badge tone="neutral" pill>
                Vòng lặp {loopCount}/3
              </Badge>
              <Badge tone="neutral" pill>
                Viết lại {rewriteCount}/{maxRewrites}
              </Badge>
              {coverageScore > 0 && (
                <Badge tone="neutral" pill>
                  Độ phủ: {Math.round(coverageScore * 100)}%
                </Badge>
              )}
              {!isConnected && !isTerminal && (
                <Badge tone="warning" pill>
                  Đang kết nối lại…
                </Badge>
              )}
            </div>
          </div>

          <div className="header-actions mws-progress-actions">
            {status === "COMPLETED" && sessionId && (
              <>
                <Button
                  variant="primary"
                  size="sm"
                  leftIcon={<Icon icon={FileText} size={14} />}
                  onClick={() => navigate(`/report/${sessionId}`)}
                >
                  Xem báo cáo
                </Button>
                <Link
                  to={`/graph/${sessionId}`}
                  className="mws-btn mws-btn--secondary mws-btn--sm"
                >
                  <Icon icon={Network} size={14} />
                  Đồ thị tri thức
                </Link>
              </>
            )}
            {!isTerminal && (
              <Button
                variant="danger-ghost"
                size="sm"
                onClick={handleCancelSession}
                disabled={isSubmitting}
              >
                Hủy phiên
              </Button>
            )}
          </div>
        </div>

        {/* Slim Token Budget Strip */}
        <div className="budget-panel mws-budget-strip" aria-label="Ngân sách token">
          <span className="mws-budget-label">Ngân sách token</span>
          <div
            className="mws-budget-track"
            role="progressbar"
            aria-valuenow={tokenPercent}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <div
              className={`mws-budget-fill ${tokenLevelClass}`}
              style={{ width: `${tokenPercent}%` }}
            />
          </div>
          <span className={`mws-budget-value ${tokenLevelClass}`}>
            {tokensUsed.toLocaleString("en-US")} / {tokenBudget.toLocaleString("en-US")} tokens
          </span>
        </div>

        {/* Primary 6-Step Horizontal Stepper */}
        <Stepper
          steps={STEPPER_ITEMS}
          activeStepId={currentStep}
          isComplete={status === "COMPLETED"}
          isError={status === "FAILED" || status === "CANCELLED"}
        />
      </header>

      {/* Terminal Error / Cancelled Banner */}
      {(errorMessage || status === "FAILED" || status === "CANCELLED") && (
        <div className="error-message mws-error-banner" role="alert">
          <Icon icon={AlertTriangle} size={16} />
          <div className="mws-error-banner-body">
            <span>
              {parsedError.message ||
                (status === "CANCELLED" ? "Phiên đã bị hủy bởi người dùng." : "Phiên thất bại.")}
            </span>
            {actionError && <span className="mws-error-banner-sub">{actionError}</span>}
            {status === "FAILED" && parsedError.kind === "pdf_rejected" && (
              <div className="mws-error-banner-actions">
                <Button
                  variant="primary"
                  size="sm"
                  leftIcon={<Icon icon={UploadCloud} size={14} />}
                  onClick={handleReturnToReuploadPdf}
                  disabled={isSubmitting}
                >
                  Tải lại tệp PDF khác
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={<Icon icon={Play} size={14} />}
                  onClick={handleContinueWithoutPdf}
                  disabled={isSubmitting}
                >
                  {isSubmitting ? "Đang khởi tạo..." : "Chạy tiếp không dùng PDF"}
                </Button>
              </div>
            )}
            {status === "FAILED" && parsedError.kind === "topic_rejected" && (
              <div className="mws-error-banner-actions">
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={<Icon icon={RotateCcw} size={14} />}
                  onClick={handleReturnToEditTopic}
                >
                  Chỉnh sửa đề tài
                </Button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Completed Banner */}
      {status === "COMPLETED" && sessionId && (
        <div className="success-banner mws-success-strip">
          <span className="mws-success-strip-left">
            <Icon icon={CheckCircle2} size={16} />
            <span>Khảo sát đã hoàn tất và đã qua kiểm định trích dẫn.</span>
          </span>
          <Button variant="primary" size="sm" onClick={() => navigate(`/report/${sessionId}`)}>
            Mở báo cáo chi tiết
          </Button>
        </div>
      )}

      {/* Viewport-Filling 2-Column Workspace */}
      <div className="mws-progress-grid">
        <Panel title="Nhật ký" flush className="mws-progress-panel">
          <div className="mws-timeline-scroll" ref={feedScrollRef}>
            {logs.length === 0 ? (
              <div className="mws-empty-state">
                <Icon icon={Clock} size={20} />
                <p>Đang khởi tạo phiên và chờ sự kiện thời gian thực từ hệ thống…</p>
              </div>
            ) : (
              <ol className="mws-timeline">
                {logs.map((log, i) => {
                  const kind = classifyLogEntry(log);
                  const markerIcon =
                    kind === "hitl"
                      ? UserCheck
                      : kind === "error"
                        ? AlertCircle
                        : kind === "warning"
                          ? AlertTriangle
                          : CircleDot;
                  return (
                    <li
                      key={log.eventId ? `evt-${log.eventId}` : `local-${i}`}
                      className={`mws-timeline-item is-${kind}`}
                    >
                      <span className="mws-timeline-time">{formatTime24(log.timestamp)}</span>
                      <span className="mws-timeline-marker-col" aria-hidden="true">
                        <span className="mws-timeline-icon">
                          <Icon icon={markerIcon} size={13} />
                        </span>
                      </span>
                      <span className="mws-timeline-msg">{log.message}</span>
                    </li>
                  );
                })}
              </ol>
            )}
          </div>
        </Panel>

        <Panel
          title="Nguồn tài liệu"
          subtitle={sourcesSubtitle}
          flush
          className="mws-progress-panel"
        >
          <div className="mws-sources-scroll">
            {sources.length === 0 ? (
              status === "SEARCHING" ? (
                <div className="mws-skeleton-list" aria-label="Đang tìm nguồn tài liệu">
                  {[0, 1, 2, 3].map((idx) => (
                    <div key={idx} className="mws-skeleton-row">
                      <div className="mws-skeleton-line" />
                      <div className="mws-skeleton-line mws-skeleton-line--short" />
                    </div>
                  ))}
                </div>
              ) : (
                <div className="mws-empty-state">
                  <Icon icon={BookOpen} size={20} />
                  <p>
                    Danh sách bài báo học thuật và trang web ứng viên sẽ xuất hiện ngay sau bước tìm
                    nguồn.
                  </p>
                </div>
              )
            ) : (
              <ul className="mws-source-list">
                {orderedSources.map((src) => {
                  const isSelected = approvedSet.has(src.source_id);
                  const tierMeta = getTierMeta(src.tier ?? src.credibility_tier ?? 2);
                  const domain = extractDomain(src.url);
                  const subParts = [
                    domain || getSourceTypeLabel(src.source_type),
                    domain ? getSourceTypeLabel(src.source_type) : null,
                    src.year ? String(src.year) : null,
                  ].filter(Boolean);

                  return (
                    <li
                      key={src.source_id}
                      className={`mws-source-row ${isSelected ? "is-selected" : ""}`}
                    >
                      <span className="mws-source-ref">{src.source_id}</span>
                      <div className="mws-source-main">
                        <span className="mws-source-title" title={src.title}>
                          {src.title}
                        </span>
                        <span className="mws-source-sub">{subParts.join(" · ")}</span>
                      </div>
                      {isSelected ? (
                        <Badge tone="accent" title={tierMeta.tooltip}>
                          {isReadingPhase ? "Đang đọc" : "Đã chọn đọc"}
                        </Badge>
                      ) : (
                        <Badge tone={tierMeta.tone} title={tierMeta.tooltip}>
                          {tierMeta.label}
                        </Badge>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </Panel>
      </div>

      {/* 3 Unified Approval Sheets */}
      {pendingInterrupt?.type === "WAITING_PLAN_APPROVAL" && (
        <PlanApprovalSheet
          key={interruptKey}
          interrupt={pendingInterrupt}
          researchQuestion={researchQuestion}
          isSubmitting={isSubmitting}
          actionError={actionError}
          onApprove={handlePlanApprove}
          onModify={handlePlanModify}
          onReplan={handlePlanReplan}
          onCancel={handleInterruptCancel}
        />
      )}

      {pendingInterrupt?.type === "WAITING_SOURCE_CURATION" && (
        <SourceCurationSheet
          key={interruptKey}
          interrupt={pendingInterrupt}
          isSubmitting={isSubmitting}
          actionError={actionError}
          onApprove={handleSourceCurationApprove}
          onCancel={handleInterruptCancel}
        />
      )}

      {pendingInterrupt?.type === "WAITING_REPORT_APPROVAL" && (
        <ReportReviewSheet
          key={interruptKey}
          interrupt={pendingInterrupt}
          rewriteCount={rewriteCount}
          maxRewrites={maxRewrites}
          coverageScore={coverageScore}
          tokensUsed={tokensUsed}
          tokenBudget={tokenBudget}
          isSubmitting={isSubmitting}
          isTranslating={isTranslating}
          actionError={actionError}
          translationWarning={translationWarning}
          translatedDrafts={translatedDrafts}
          onSwitchLanguage={handleDraftLanguageSwitch}
          onApprove={handleReportApprove}
          onRewrite={handleReportRewrite}
          onCancel={handleInterruptCancel}
        />
      )}
    </div>
  );
}
