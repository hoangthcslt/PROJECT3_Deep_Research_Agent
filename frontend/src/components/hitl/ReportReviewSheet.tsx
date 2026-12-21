/**
 * ReportReviewSheet — HITL 3 (Cần bạn xác nhận · bước 3/3)
 * Uses shared near-fullscreen Sheet, Source Serif 4 preview with working superscript citations,
 * Audit Summary Strip, Version Switcher + LCS Diff, VI | EN switcher, and sticky footer (no emojis).
 */

import { useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertTriangle,
  GitCompare,
  History,
  Loader2,
  ShieldCheck,
} from "lucide-react";
import {
  Badge,
  Button,
  Icon,
  SegmentedControl,
  Sheet,
  type SegmentedOption,
} from "../ui";
import type {
  DraftHistoryEntry,
  PendingInterrupt,
  ReportLanguage,
  RewriteMode,
} from "../../types/research";
import { buildCitationNumberMap, preprocessCitations } from "../../utils/citations";
import { HITL_STEP_META } from "../../utils/labels";

interface DiffLine {
  kind: "same" | "add" | "del";
  text: string;
}

function computeLineDiff(beforeText: string, afterText: string): DiffLine[] {
  const a = beforeText.split("\n");
  const b = afterText.split("\n");
  const m = a.length;
  const n = b.length;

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
  while (i < m) result.push({ kind: "del", text: a[i++] });
  while (j < n) result.push({ kind: "add", text: b[j++] });
  return result;
}

function detectClientLang(text: string): ReportLanguage {
  return /[ăâđêôơưàáạảãèéẹẻẽìíịỉĩòóọỏõùúụủũỳýỵỷỹ]/i.test(text) ? "vi" : "en";
}

const REPORT_SECTION_OPTIONS = [
  "1. Tóm tắt Điều hành",
  "2. Bối cảnh & Cơ sở Lý thuyết",
  "3. Phân tích Chuyên sâu & Ma trận So sánh",
  "4. Hạn chế & Thảo luận mở",
];

const BILINGUAL_OPTIONS: readonly SegmentedOption<ReportLanguage>[] = [
  { value: "vi", label: "VI", ariaLabel: "Tiếng Việt" },
  { value: "en", label: "EN", ariaLabel: "English" },
] as const;

export interface ReportReviewSheetProps {
  interrupt: PendingInterrupt;
  rewriteCount: number;
  maxRewrites: number;
  coverageScore: number;
  tokensUsed: number;
  tokenBudget: number;
  isSubmitting: boolean;
  isTranslating: boolean;
  actionError: string | null;
  translationWarning: string | null;
  translatedDrafts: Record<string, { markdown: string; warning?: string | null }>;
  onSwitchLanguage: (
    targetLang: ReportLanguage,
    resolvedVersion: number,
    nativeLang: ReportLanguage,
    setActiveLang: (lang: ReportLanguage | null) => void
  ) => void;
  onApprove: (options: {
    selectedVersion?: number;
    selectedLanguage?: ReportLanguage;
  }) => void;
  onRewrite: (options: {
    feedback: string;
    sections: string[];
    rewriteMode: RewriteMode;
    canReSearch: boolean;
  }) => void;
  onCancel: () => void;
}

export function ReportReviewSheet({
  interrupt,
  rewriteCount,
  maxRewrites,
  coverageScore,
  tokensUsed,
  tokenBudget,
  isSubmitting,
  isTranslating,
  actionError,
  translationWarning,
  translatedDrafts,
  onSwitchLanguage,
  onApprove,
  onRewrite,
  onCancel,
}: ReportReviewSheetProps) {
  const rewritePanelRef = useRef<HTMLDivElement | null>(null);
  const [showRewriteBox, setShowRewriteBox] = useState(false);
  const [rewriteFeedback, setRewriteFeedback] = useState("");
  const [rewriteSections, setRewriteSections] = useState<string[]>([]);
  const [rewriteMode, setRewriteMode] = useState<RewriteMode>("rewrite_only");
  const [viewingVersion, setViewingVersion] = useState<number | null>(null);
  const [showDiff, setShowDiff] = useState(false);
  const [activeDraftLang, setActiveDraftLang] = useState<ReportLanguage | null>(null);

  const meta = HITL_STEP_META.WAITING_REPORT_APPROVAL;
  const effectiveRewriteCount = interrupt.rewrite_count ?? rewriteCount;
  const effectiveMaxRewrites = interrupt.max_rewrites ?? maxRewrites;
  const rewriteLimitReached = effectiveRewriteCount >= effectiveMaxRewrites;

  const draftHistory: DraftHistoryEntry[] = useMemo(
    () => interrupt.draft_history || [],
    [interrupt.draft_history]
  );
  const latestVersionIndex = draftHistory.length > 0 ? draftHistory.length - 1 : 0;
  const resolvedVersion =
    viewingVersion !== null && viewingVersion < draftHistory.length
      ? viewingVersion
      : latestVersionIndex;
  const activeHistoryEntry = draftHistory.find((e) => e.version === resolvedVersion);

  const baseDraftMarkdown =
    activeHistoryEntry?.markdown ?? interrupt.report_draft ?? "Chưa có nội dung bản nháp.";
  const nativeDraftLang: ReportLanguage =
    activeHistoryEntry?.language ||
    interrupt.report_language ||
    detectClientLang(baseDraftMarkdown);
  const effectiveDraftLang: ReportLanguage = activeDraftLang || nativeDraftLang;
  const translationKey = `v${resolvedVersion}_${effectiveDraftLang}`;
  const displayedDraftMarkdown =
    effectiveDraftLang !== nativeDraftLang && translatedDrafts[translationKey]
      ? translatedDrafts[translationKey].markdown
      : baseDraftMarkdown;

  const processedDraft = useMemo(
    () => preprocessCitations(displayedDraftMarkdown),
    [displayedDraftMarkdown]
  );
  const citationNumbers = useMemo(
    () => buildCitationNumberMap(displayedDraftMarkdown),
    [displayedDraftMarkdown]
  );

  const activeAudit = activeHistoryEntry?.citation_audit || interrupt.citation_audit || {};
  const activeCov =
    typeof activeHistoryEntry?.coverage_score === "number"
      ? activeHistoryEntry.coverage_score
      : (interrupt.coverage_score ?? coverageScore);
  const coveragePct = Math.round(activeCov * 100);
  const validCount = activeAudit.valid_citations_count ?? activeAudit.total_citations ?? 0;
  const deadCount = activeAudit.dead_link_source_ids?.length ?? 0;
  const prunedCount = activeAudit.uncited_claim_sentences_pruned ?? 0;

  const remainingTokens = interrupt.remaining_tokens ?? Math.max(0, tokenBudget - tokensUsed);
  const canReSearch = remainingTokens >= 20_000;

  const openRewriteBox = () => {
    setShowRewriteBox(true);
    window.setTimeout(() => {
      rewritePanelRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 60);
  };

  const versionLabel = resolvedVersion === 0 ? "Bản gốc v0" : `Bản sửa v${resolvedVersion}`;
  const langLabel = effectiveDraftLang === "vi" ? "Tiếng Việt" : "English";

  return (
    <Sheet
      dialogAriaLabel={meta.dialogAriaLabel}
      stepIndicator={meta.indicator}
      title={meta.title}
      subtitle="Kiểm tra độ phủ, trích dẫn và nội dung trước khi xuất bản báo cáo chính thức."
      headerMeta={
        <Badge tone="neutral" pill>
          Lượt viết lại: {effectiveRewriteCount} / {effectiveMaxRewrites}
        </Badge>
      }
      toolbar={
        <div className="mws-review-toolbar">
          <div className="audit-summary-bar mws-audit-strip" aria-label="Chỉ số kiểm định báo cáo">
            <span className={`mws-audit-item ${coveragePct < 50 ? "mws-audit-item--warn" : ""}`}>
              <Icon icon={ShieldCheck} size={14} />
              Độ phủ: <strong>{coveragePct}%</strong>
            </span>
            <span className="mws-audit-item">
              Trích dẫn hợp lệ: <strong>{validCount}</strong>
            </span>
            <span className="mws-audit-item">
              Link hỏng đã lọc: <strong>{deadCount}</strong>
            </span>
            <span className="mws-audit-item">
              Câu thiếu nguồn đã xử lý: <strong>{prunedCount}</strong>
            </span>
          </div>

          <div className="mws-review-controls-row">
            <div className="mws-version-bar">
              {draftHistory.length > 0 && (
                <>
                  <Icon icon={History} size={14} />
                  {draftHistory.map((entry) => (
                    <button
                      key={entry.version}
                      type="button"
                      className={`mws-version-btn ${resolvedVersion === entry.version ? "is-active" : ""}`}
                      onClick={() => {
                        setViewingVersion(entry.version);
                        setActiveDraftLang(null);
                        if (entry.version === 0) setShowDiff(false);
                      }}
                    >
                      {entry.version === 0 ? "Bản gốc v0" : `Bản sửa v${entry.version}`}
                    </button>
                  ))}
                  {resolvedVersion > 0 && (
                    <button
                      type="button"
                      className={`mws-version-btn ${showDiff ? "is-active" : ""}`}
                      onClick={() => setShowDiff((prev) => !prev)}
                    >
                      <Icon icon={GitCompare} size={13} />
                      Xem thay đổi so với bản trước
                    </button>
                  )}
                </>
              )}
            </div>

            <SegmentedControl
              ariaLabel="Chuyển ngôn ngữ bản nháp"
              options={BILINGUAL_OPTIONS}
              value={effectiveDraftLang}
              compact
              disabled={isTranslating || isSubmitting}
              className="bilingual-switcher"
              onChange={(lang) =>
                onSwitchLanguage(lang, resolvedVersion, nativeDraftLang, setActiveDraftLang)
              }
            />
          </div>
        </div>
      }
      footerMeta={`Đang xem ${versionLabel} · ${langLabel}`}
      footerActions={
        <>
          <Button
            variant="danger-ghost"
            size="md"
            disabled={isSubmitting || isTranslating}
            onClick={onCancel}
          >
            Hủy phiên
          </Button>
          {!showRewriteBox ? (
            <Button
              variant="secondary"
              size="md"
              disabled={isSubmitting || isTranslating || rewriteLimitReached}
              onClick={openRewriteBox}
            >
              Yêu cầu viết lại
            </Button>
          ) : (
            <Button
              variant="secondary"
              size="md"
              disabled={isSubmitting || isTranslating}
              onClick={() =>
                onRewrite({
                  feedback: rewriteFeedback,
                  sections: rewriteSections,
                  rewriteMode,
                  canReSearch,
                })
              }
            >
              Gửi yêu cầu viết lại
            </Button>
          )}
          <Button
            variant="primary"
            size="md"
            disabled={isSubmitting || isTranslating}
            onClick={() =>
              onApprove({
                selectedVersion: draftHistory.length > 0 ? resolvedVersion : undefined,
                selectedLanguage: activeDraftLang ?? undefined,
              })
            }
          >
            Phê duyệt & Xuất bản
            {draftHistory.length > 1 && resolvedVersion !== latestVersionIndex
              ? ` (v${resolvedVersion})`
              : ""}
          </Button>
        </>
      }
    >
      {(interrupt.rewrite_warning || translationWarning) && (
        <div className="scope-warning-banner mws-alert-banner mws-alert-banner--warning" role="alert">
          <Icon icon={AlertTriangle} size={16} />
          <div>{interrupt.rewrite_warning || translationWarning}</div>
        </div>
      )}

      {isTranslating && (
        <div className="mws-alert-banner mws-alert-banner--accent" role="status">
          <Icon icon={Loader2} size={15} />
          <span>Đang dịch báo cáo và kiểm định bảo toàn trích dẫn…</span>
        </div>
      )}

      <div className="draft-preview-box markdown-body mws-report-article mws-draft-surface">
        {showDiff && resolvedVersion > 0 ? (
          <div className="diff-view mws-diff-surface">
            {computeLineDiff(
              draftHistory.find((e) => e.version === resolvedVersion - 1)?.markdown || "",
              displayedDraftMarkdown
            ).map((line, i) => (
              <div key={i} className={`mws-diff-line diff-${line.kind}`}>
                <span className="mws-diff-marker">
                  {line.kind === "add" ? "+" : line.kind === "del" ? "-" : " "}
                </span>
                <span>{line.text || "\u00A0"}</span>
              </div>
            ))}
          </div>
        ) : (
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
              table: ({ children }) => (
                <div className="mws-table-scroll">
                  <table>{children}</table>
                </div>
              ),
              a: ({ href, children }) => {
                if (href && href.startsWith("#cite-")) {
                  const refId = href.slice("#cite-".length);
                  const num = citationNumbers.get(refId);
                  return (
                    <span
                      className="mws-cite-chip"
                      data-ref-id={refId}
                      title={refId}
                    >
                      {num ?? refId}
                    </span>
                  );
                }
                if (href && href.startsWith("#ref-anchor-")) {
                  const refId = href.slice("#ref-anchor-".length);
                  return <span className="mws-ref-anchor">{refId}</span>;
                }
                return (
                  <a href={href} target="_blank" rel="noopener noreferrer">
                    {children}
                  </a>
                );
              },
            }}
          >
            {processedDraft}
          </ReactMarkdown>
        )}
      </div>

      {showRewriteBox && (
        <div ref={rewritePanelRef} className="rewrite-box mws-rewrite-panel">
          <div className="mws-rewrite-modes">
            <label
              className={`mws-rewrite-mode-card ${
                rewriteMode === "rewrite_only" ? "is-active" : ""
              }`}
            >
              <input
                type="radio"
                name="rewrite-mode"
                checked={rewriteMode === "rewrite_only"}
                onChange={() => setRewriteMode("rewrite_only")}
              />
              <span>Chỉ viết lại từ nguồn hiện có</span>
            </label>
            <label
              className={`mws-rewrite-mode-card ${
                rewriteMode === "re_search" ? "is-active" : ""
              } ${!canReSearch ? "is-disabled" : ""}`}
              title={
                canReSearch
                  ? "Thực hiện tối đa 1 vòng tìm kiếm mục tiêu (≤ 2 truy vấn, ≤ 3 nguồn mới)"
                  : `Cần tối thiểu 20.000 token còn lại (hiện còn ${remainingTokens.toLocaleString("en-US")} tokens)`
              }
            >
              <input
                type="radio"
                name="rewrite-mode"
                disabled={!canReSearch}
                checked={rewriteMode === "re_search"}
                onChange={() => setRewriteMode("re_search")}
              />
              <span>Tìm thêm nguồn mới & bổ sung vào báo cáo</span>
            </label>
          </div>

          <span className="mws-field-label">
            Chọn phần cần viết lại (tùy chọn — để trống để sửa tổng thể; Mục 5 tự đồng bộ)
          </span>
          <div className="mws-section-chips">
            {REPORT_SECTION_OPTIONS.map((sec) => {
              const checked = rewriteSections.includes(sec);
              return (
                <label
                  key={sec}
                  className={`mws-section-chip ${checked ? "is-checked" : ""}`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() =>
                      setRewriteSections((prev) =>
                        prev.includes(sec) ? prev.filter((s) => s !== sec) : [...prev, sec]
                      )
                    }
                  />
                  <span>{sec}</span>
                </label>
              );
            })}
          </div>

          <textarea
            rows={3}
            value={rewriteFeedback}
            onChange={(e) => setRewriteFeedback(e.target.value)}
            placeholder="Nhập phản hồi cụ thể (ví dụ: Bổ sung ma trận so sánh độ trễ và giải thích rõ cơ chế checkpoint)..."
            className="mws-textarea"
          />
        </div>
      )}

      {actionError && (
        <div className="error-message mws-error-banner" role="alert">
          <Icon icon={AlertTriangle} size={16} />
          <span>{actionError}</span>
        </div>
      )}
    </Sheet>
  );
}
