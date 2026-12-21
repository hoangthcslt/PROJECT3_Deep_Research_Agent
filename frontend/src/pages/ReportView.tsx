/**
 * ReportView Page — Screen 3: 3-Column Academic Report, Superscript Citations & Export Dropdown
 *
 * Implements UC-08 (View report, interactive [^REF_X] citation popover, export .md)
 * and UC-11 (Export PDF & BibTeX).
 */

import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Link, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertTriangle,
  ChevronDown,
  Download,
  ExternalLink,
  Loader2,
  Network,
  X,
} from "lucide-react";
import {
  Badge,
  Button,
  Icon,
  SegmentedControl,
  type SegmentedOption,
} from "../components/ui";
import { api } from "../services/api";
import type {
  ReportLanguage,
  ResearchReportResponse,
  SourceMetadata,
} from "../types/research";
import {
  buildCitationNumberMap,
  extractCitedRefIds,
  extractReportHeadings,
  preprocessCitations,
  slugifyHeading,
} from "../utils/citations";
import { getTierMeta } from "../utils/labels";
import { cleanSnippet } from "../utils/snippet";

function detectReportLang(text: string): ReportLanguage {
  return /[ăâđêôơưàáạảãèéẹẻẽìíịỉĩòóọỏõùúụủũỳýỵỷỹ]/i.test(text) ? "vi" : "en";
}

function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (onStoreChange) => {
      if (typeof window === "undefined") return () => {};
      const mql = window.matchMedia(query);
      mql.addEventListener("change", onStoreChange);
      return () => mql.removeEventListener("change", onStoreChange);
    },
    () => (typeof window !== "undefined" ? window.matchMedia(query).matches : false),
    () => false
  );
}

const BILINGUAL_OPTIONS: readonly SegmentedOption<ReportLanguage>[] = [
  { value: "vi", label: "VI", ariaLabel: "Tiếng Việt" },
  { value: "en", label: "EN", ariaLabel: "English" },
] as const;

export default function ReportView() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const isNarrowViewport = useMediaQuery("(max-width: 1120px)");
  const dropdownRef = useRef<HTMLDivElement | null>(null);

  const [reportData, setReportData] = useState<ResearchReportResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportingFormat, setExportingFormat] = useState<string | null>(null);
  const [exportOpen, setExportOpen] = useState(false);
  const [activeCitation, setActiveCitation] = useState<SourceMetadata | null>(null);
  const [highlightedRefId, setHighlightedRefId] = useState<string | null>(null);
  const [activeHeadingId, setActiveHeadingId] = useState<string | null>(null);
  const [selectedLang, setSelectedLang] = useState<ReportLanguage | null>(null);
  const [translatedByLang, setTranslatedByLang] = useState<
    Partial<Record<ReportLanguage, { markdown: string; warning?: string | null }>>
  >({});
  const [isTranslating, setIsTranslating] = useState(false);
  const [translateWarning, setTranslateWarning] = useState<string | null>(null);

  useEffect(() => {
    if (!sessionId) return;
    let cancelled = false;

    const load = async () => {
      setIsLoading(true);
      setError(null);
      setSelectedLang(null);
      setTranslatedByLang({});
      setTranslateWarning(null);
      setActiveCitation(null);
      try {
        const data = await api.getReport(sessionId);
        if (!cancelled) {
          setReportData(data);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Chưa có báo cáo cho phiên này.");
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    };

    void load();
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  // Close Export dropdown on outside click or Escape
  useEffect(() => {
    if (!exportOpen) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setExportOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setExportOpen(false);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [exportOpen]);

  const baseMarkdown = reportData?.markdown_content || "";
  const nativeLang: ReportLanguage = detectReportLang(baseMarkdown);
  const effectiveLang: ReportLanguage = selectedLang || nativeLang;
  const markdownContent =
    selectedLang && selectedLang !== nativeLang && translatedByLang[selectedLang]
      ? translatedByLang[selectedLang]!.markdown
      : baseMarkdown;

  const headings = useMemo(() => extractReportHeadings(markdownContent), [markdownContent]);
  const renderedMarkdown = useMemo(() => preprocessCitations(markdownContent), [markdownContent]);
  const citationNumbers = useMemo(() => buildCitationNumberMap(markdownContent), [markdownContent]);
  const citedIdsInBody = useMemo(() => extractCitedRefIds(markdownContent), [markdownContent]);

  // Track active section heading for sticky TOC highlight
  useEffect(() => {
    if (headings.length === 0 || typeof IntersectionObserver === "undefined") return;
    const elements = headings
      .map((h) => document.getElementById(h.id))
      .filter((el): el is HTMLElement => Boolean(el));
    if (elements.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.find((e) => e.isIntersecting);
        if (visible?.target.id) {
          setActiveHeadingId(visible.target.id);
        }
      },
      { rootMargin: "-72px 0px -65% 0px", threshold: 0 }
    );
    for (const el of elements) observer.observe(el);
    return () => observer.disconnect();
  }, [headings]);

  const citationsById = useMemo(() => {
    const map = new Map<string, SourceMetadata>();
    for (const src of reportData?.citations || []) {
      map.set(src.source_id, src);
    }
    return map;
  }, [reportData]);

  const handleLanguageSwitch = async (targetLang: ReportLanguage) => {
    if (!sessionId || !reportData || targetLang === effectiveLang) return;
    setExportError(null);
    setTranslateWarning(null);

    if (targetLang === nativeLang) {
      setSelectedLang(null);
      return;
    }

    const cached = translatedByLang[targetLang];
    if (cached) {
      setSelectedLang(targetLang);
      setTranslateWarning(cached.warning || null);
      return;
    }

    setIsTranslating(true);
    try {
      const res = await api.translateReport(sessionId, targetLang);
      setTranslatedByLang((prev) => ({
        ...prev,
        [targetLang]: { markdown: res.markdown_content, warning: res.warning },
      }));
      setSelectedLang(targetLang);
      setTranslateWarning(res.warning || null);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Dịch báo cáo thất bại.");
    } finally {
      setIsTranslating(false);
    }
  };

  const handleExport = async (format: "md" | "pdf" | "bib") => {
    if (!sessionId) return;
    setExportOpen(false);
    setExportError(null);
    setExportingFormat(format);
    try {
      const blob = await api.exportReport(
        sessionId,
        format,
        selectedLang ? effectiveLang : undefined
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download =
        format === "bib"
          ? `references_${sessionId.slice(0, 8)}.bib`
          : `research_report_${sessionId.slice(0, 8)}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Xuất tệp thất bại.");
    } finally {
      setExportingFormat(null);
    }
  };

  const resolveCitationMeta = (refId: string): SourceMetadata =>
    citationsById.get(refId) || {
      source_id: refId,
      title: `Nguồn ${refId}`,
      authors: [],
      source_type: "webpage",
    };

  const handleCitationClick = (refId: string) => {
    setActiveCitation(resolveCitationMeta(refId));
    setHighlightedRefId(refId);
    const target = document.getElementById(`ref-${refId}`);
    if (target) {
      target.scrollIntoView({ behavior: "smooth", block: "center" });
    }
    window.setTimeout(() => {
      setHighlightedRefId((curr) => (curr === refId ? null : curr));
    }, 2400);
  };

  const coverageScore =
    typeof reportData?.evaluation_scores?.coverage_score === "number"
      ? reportData.evaluation_scores.coverage_score
      : null;
  const coveragePct = coverageScore !== null ? Math.round(coverageScore * 100) : null;
  const isLowCoverage = coveragePct !== null && coveragePct < 50;
  const tokensUsed =
    typeof reportData?.evaluation_scores?.tokens_used === "number"
      ? reportData.evaluation_scores.tokens_used
      : null;
  const totalSourcesCount = reportData?.citations?.length ?? 0;
  const citedCount = citedIdsInBody.length;

  const citationCardElement = activeCitation ? (
    <div
      className={`mws-citation-card ${isNarrowViewport ? "mws-citation-card--floating" : ""}`}
      role="region"
      aria-label="Thông tin nguồn trích dẫn"
    >
      <div className="mws-citation-card-head">
        <div className="mws-citation-card-badges">
          <Badge tone="accent" mono>
            {activeCitation.source_id}
          </Badge>
          {(() => {
            const tierMeta = getTierMeta(
              activeCitation.tier ?? activeCitation.credibility_tier ?? 2
            );
            return (
              <Badge tone={tierMeta.tone} title={tierMeta.tooltip}>
                {tierMeta.label}
              </Badge>
            );
          })()}
        </div>
        <Button
          variant="ghost"
          size="sm"
          iconOnly
          onClick={() => setActiveCitation(null)}
          aria-label="Đóng popover trích dẫn"
        >
          <Icon icon={X} size={14} />
        </Button>
      </div>

      <h4 className="mws-citation-card-title">{activeCitation.title}</h4>

      <div className="mws-citation-card-meta">
        {activeCitation.authors?.length > 0 && (
          <span>Tác giả: {activeCitation.authors.join(", ")}</span>
        )}
        {activeCitation.year && <span>Năm: {activeCitation.year}</span>}
        {activeCitation.doi && (
          <span className="mws-citation-card-doi">DOI: {activeCitation.doi}</span>
        )}
        {typeof activeCitation.citation_count === "number" && (
          <span>Trích dẫn: {activeCitation.citation_count.toLocaleString("vi-VN")}</span>
        )}
      </div>

      {activeCitation.content_snippet && (
        <p className="mws-citation-card-snippet">
          {cleanSnippet(activeCitation.content_snippet, 240)}
        </p>
      )}

      <div className="mws-citation-card-actions">
        {activeCitation.url && (
          <a
            href={activeCitation.url}
            target="_blank"
            rel="noopener noreferrer"
            className="mws-citation-card-link"
          >
            <span>Mở nguồn gốc</span>
            <Icon icon={ExternalLink} size={12} />
          </a>
        )}
      </div>
    </div>
  ) : null;

  let headingCounter = 0;

  return (
    <div className="mws-report-page">
      {/* Column 1: Sticky Table of Contents */}
      <aside className="report-toc mws-report-toc" aria-label="Mục lục báo cáo">
        <p className="mws-toc-label">Mục lục</p>
        <nav className="mws-toc-nav">
          {headings.map((h) => (
            <a
              key={h.id}
              href={`#${h.id}`}
              className={`toc-item mws-toc-item toc-level-${h.level} ${
                activeHeadingId === h.id ? "is-active" : ""
              }`}
              onClick={() => setActiveHeadingId(h.id)}
            >
              {h.text}
            </a>
          ))}
        </nav>
      </aside>

      {/* Column 2: Centered Reading Canvas */}
      <main className="mws-report-center">
        <div className="mws-report-toolbar">
          <SegmentedControl
            ariaLabel="Ngôn ngữ hiển thị báo cáo"
            options={BILINGUAL_OPTIONS}
            value={effectiveLang}
            compact
            disabled={!reportData || isTranslating}
            className="bilingual-switcher"
            onChange={handleLanguageSwitch}
          />

          <div className="mws-dropdown" ref={dropdownRef}>
            <Button
              variant="primary"
              size="md"
              disabled={!reportData || exportingFormat !== null}
              aria-haspopup="menu"
              aria-expanded={exportOpen}
              leftIcon={<Icon icon={Download} size={14} />}
              rightIcon={<Icon icon={ChevronDown} size={14} />}
              onClick={() => setExportOpen((prev) => !prev)}
            >
              {exportingFormat ? "Đang xuất..." : "Xuất"}
            </Button>

            {exportOpen && (
              <div className="mws-dropdown-menu" role="menu">
                <button
                  type="button"
                  role="menuitem"
                  className="mws-dropdown-item"
                  onClick={() => handleExport("md")}
                >
                  Markdown (.md)
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className="mws-dropdown-item"
                  onClick={() => handleExport("pdf")}
                >
                  PDF (.pdf)
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className="mws-dropdown-item"
                  onClick={() => handleExport("bib")}
                >
                  BibTeX (.bib)
                </button>
              </div>
            )}
          </div>

          {sessionId && (
            <Link
              to={`/graph/${sessionId}`}
              className="mws-btn mws-btn--secondary mws-btn--md"
            >
              <Icon icon={Network} size={14} />
              Đồ thị tri thức
            </Link>
          )}
        </div>

        {/* Compact Metrics Strip on Narrow Viewports (< 1120px) */}
        {reportData && (
          <div className="mws-mobile-metrics">
            <span>
              Nguồn trích dẫn: <strong>{citedCount > 0 ? citedCount : totalSourcesCount}</strong>
            </span>
            {coveragePct !== null && (
              <span className={isLowCoverage ? "mws-metric-value--warn" : ""}>
                Độ phủ: <strong>{coveragePct}%</strong>
              </span>
            )}
            {tokensUsed !== null && (
              <span>
                Token: <strong>{tokensUsed.toLocaleString("vi-VN")}</strong>
              </span>
            )}
          </div>
        )}

        {isTranslating && (
          <div className="mws-alert-banner mws-alert-banner--accent" role="status">
            <Icon icon={Loader2} size={15} />
            <span>Đang dịch báo cáo và kiểm định bảo toàn trích dẫn…</span>
          </div>
        )}

        {translateWarning && (
          <div className="scope-warning-banner mws-alert-banner mws-alert-banner--warning" role="alert">
            <Icon icon={AlertTriangle} size={16} />
            <div>{translateWarning}</div>
          </div>
        )}

        {exportError && (
          <div className="error-message mws-error-banner" role="alert">
            <Icon icon={AlertTriangle} size={16} />
            <span>{exportError}</span>
          </div>
        )}

        <article className="markdown-body mws-report-article">
          {isLoading ? (
            <div className="mws-skeleton-list" aria-label="Đang tải báo cáo">
              <div className="mws-skeleton-line" />
              <div className="mws-skeleton-line mws-skeleton-line--short" />
              <div className="mws-skeleton-line" />
              <div className="mws-skeleton-line" />
            </div>
          ) : error ? (
            <div className="error-message mws-error-banner" role="alert">
              <Icon icon={AlertTriangle} size={16} />
              <span>
                {error}{" "}
                {sessionId && (
                  <Link to={`/research/${sessionId}`}>Quay lại trang tiến trình</Link>
                )}
              </span>
            </div>
          ) : (
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                h1: ({ children }) => {
                  const id = `${slugifyHeading(String(children))}-${headingCounter++}`;
                  return <h1 id={id}>{children}</h1>;
                },
                h2: ({ children }) => {
                  const id = `${slugifyHeading(String(children))}-${headingCounter++}`;
                  return <h2 id={id}>{children}</h2>;
                },
                h3: ({ children }) => {
                  const id = `${slugifyHeading(String(children))}-${headingCounter++}`;
                  return <h3 id={id}>{children}</h3>;
                },
                table: ({ children }) => (
                  <div className="mws-table-scroll">
                    <table>{children}</table>
                  </div>
                ),
                a: ({ href, children }) => {
                  if (href && href.startsWith("#cite-")) {
                    const refId = href.slice("#cite-".length);
                    const meta = citationsById.get(refId);
                    const displayNum = citationNumbers.get(refId) ?? refId;
                    const isActive = activeCitation?.source_id === refId;
                    return (
                      <button
                        type="button"
                        className={`citation-pill mws-cite-chip ${isActive ? "is-active" : ""}`}
                        data-ref-id={refId}
                        aria-label={`Trích dẫn ${refId}`}
                        onClick={() => handleCitationClick(refId)}
                        onMouseEnter={() => setActiveCitation(resolveCitationMeta(refId))}
                        onFocus={() => setActiveCitation(resolveCitationMeta(refId))}
                        title={
                          meta
                            ? `[${refId}] ${meta.title} (${meta.year || "n.d."})`
                            : refId
                        }
                      >
                        {displayNum}
                      </button>
                    );
                  }
                  if (href && href.startsWith("#ref-anchor-")) {
                    const refId = href.slice("#ref-anchor-".length);
                    const isHighlighted = highlightedRefId === refId;
                    return (
                      <span
                        id={`ref-${refId}`}
                        className={`mws-ref-anchor ${isHighlighted ? "is-highlighted" : ""}`}
                      >
                        {refId}
                      </span>
                    );
                  }
                  return (
                    <a href={href} target="_blank" rel="noopener noreferrer">
                      {children}
                    </a>
                  );
                },
              }}
            >
              {renderedMarkdown}
            </ReactMarkdown>
          )}
        </article>
      </main>

      {/* Column 3: Right Rail — Session Metrics + Low-Coverage Alert + Source Inspector */}
      <aside className="mws-report-rail" aria-label="Thông tin phiên và nguồn trích dẫn">
        {reportData && (
          <div className="mws-metrics-strip">
            <div className="mws-metric-block">
              <span className="mws-metric-label">Nguồn trích dẫn</span>
              <span className="mws-metric-value">
                {citedCount > 0 ? citedCount : totalSourcesCount}
              </span>
              {citedCount > 0 && totalSourcesCount > citedCount && (
                <span className="mws-metric-sub">trên {totalSourcesCount} nguồn ứng viên</span>
              )}
            </div>

            {coveragePct !== null && (
              <div className="mws-metric-block">
                <span className="mws-metric-label">Độ phủ</span>
                <span
                  className={`mws-metric-value ${isLowCoverage ? "mws-metric-value--warn" : ""}`}
                  title="Điểm độ phủ do Reflector chấm (ngưỡng đạt chuẩn >= 75%). Dưới 50% cho thấy bằng chứng còn hạn chế."
                >
                  {coveragePct}%
                </span>
              </div>
            )}

            {tokensUsed !== null && (
              <div className="mws-metric-block">
                <span className="mws-metric-label">Token đã dùng</span>
                <span className="mws-metric-value mws-metric-value--mono">
                  {tokensUsed.toLocaleString("vi-VN")}
                </span>
              </div>
            )}
          </div>
        )}

        {isLowCoverage && (
          <div
            className="mws-coverage-alert"
            role="note"
            title="Điểm độ phủ dưới 50% nghĩa là hệ thống chỉ thu thập được ít nguồn trực tiếp trả lời các câu hỏi phụ. Nên đối chiếu thêm trước khi trích dẫn."
          >
            <Icon icon={AlertTriangle} size={15} />
            <span>
              Độ phủ thấp ({coveragePct}%). Bằng chứng thu thập được còn hạn chế nên chưa đủ để đối
              chiếu chéo toàn diện.
            </span>
          </div>
        )}

        {!isNarrowViewport &&
          (citationCardElement || (
            <div className="mws-rail-hint">
              Di chuột hoặc bấm vào số trích dẫn trong bài để xem chi tiết tác giả, năm, DOI và mở
              nguồn gốc.
            </div>
          ))}
      </aside>

      {/* Narrow-viewport fallback floating citation popover */}
      {isNarrowViewport && citationCardElement}
    </div>
  );
}
