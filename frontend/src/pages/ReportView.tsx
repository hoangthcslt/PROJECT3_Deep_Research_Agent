/**
 * ReportView Page — Screen 3: Structured Research Report, Citation Popovers & Multi-Format Export (W5-4)
 *
 * Implements UC-08 (View report, interactive [^REF_X] citation popover, export .md)
 * and UC-11 (Export PDF & BibTeX).
 */

import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ArrowLeft,
  BookOpen,
  Download,
  ExternalLink,
  FileCode2,
  FileText,
  Network,
} from "lucide-react";
import { api } from "../services/api";
import type { ResearchReportResponse, SourceMetadata } from "../types/research";

function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s-]/gu, "")
    .trim()
    .replace(/\s+/g, "-");
}

/**
 * Replace `[^REF_X]` inline tags with markdown links `#cite-REF_X`
 * so ReactMarkdown renders them as interactive citation pills.
 */
function preprocessCitations(md: string): string {
  return md.replace(/\[\^(REF_[\w-]+)\]/g, (_match, refId: string) => `[${refId}](#cite-${refId})`);
}

export default function ReportView() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const [reportData, setReportData] = useState<ResearchReportResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportingFormat, setExportingFormat] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<SourceMetadata | null>(null);

  useEffect(() => {
    if (!sessionId) return;
    let cancelled = false;

    const load = async () => {
      setIsLoading(true);
      setError(null);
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

  const markdownContent = reportData?.markdown_content || "";

  const citationsById = useMemo(() => {
    const map = new Map<string, SourceMetadata>();
    for (const src of reportData?.citations || []) {
      map.set(src.source_id, src);
    }
    return map;
  }, [reportData]);

  const headings = useMemo(() => {
    const matches = markdownContent.matchAll(/^(#{1,3})\s+(.+)$/gm);
    return Array.from(matches).map((m, i) => ({
      id: `${slugify(m[2])}-${i}`,
      text: m[2].trim(),
      level: m[1].length,
    }));
  }, [markdownContent]);

  const renderedMarkdown = useMemo(
    () => preprocessCitations(markdownContent),
    [markdownContent]
  );

  const handleExport = async (format: "md" | "pdf" | "bib") => {
    if (!sessionId) return;
    setExportError(null);
    setExportingFormat(format);
    try {
      const blob = await api.exportReport(sessionId, format);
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

  let headingCounter = 0;

  return (
    <div className="report-view-page">
      {/* Sidebar: Table of Contents & Sources Summary */}
      <aside className="report-toc">
        <Link to="/" className="back-link">
          <ArrowLeft size={14} /> Phiên nghiên cứu mới
        </Link>

        <h3>
          <FileText size={16} /> Mục lục
        </h3>
        <nav>
          {headings.map((h) => (
            <a
              key={h.id}
              href={`#${h.id}`}
              className={`toc-item toc-level-${h.level}`}
            >
              {h.text}
            </a>
          ))}
        </nav>

        {reportData && (
          <div className="toc-metrics">
            <h4>Chỉ số phiên</h4>
            <div className="metric-line">
              <span>Nguồn trích dẫn</span>
              <strong>{reportData.citations.length}</strong>
            </div>
            {typeof reportData.evaluation_scores.coverage_score === "number" && (
              <div className="metric-line">
                <span>Coverage Score</span>
                <strong>{(reportData.evaluation_scores.coverage_score * 100).toFixed(0)}%</strong>
              </div>
            )}
            {typeof reportData.evaluation_scores.tokens_used === "number" && (
              <div className="metric-line">
                <span>Token sử dụng</span>
                <strong>{reportData.evaluation_scores.tokens_used.toLocaleString()}</strong>
              </div>
            )}
          </div>
        )}
      </aside>

      {/* Main Report Content */}
      <main className="report-content">
        <div className="export-bar">
          <h2>📄 Báo cáo Khảo sát Khoa học</h2>
          <div className="export-buttons">
            {sessionId && (
              <Link to={`/graph/${sessionId}`} className="btn-secondary-sm">
                <Network size={14} /> Đồ thị tri thức
              </Link>
            )}
            <button
              onClick={() => handleExport("md")}
              className="btn-export"
              disabled={!reportData || exportingFormat !== null}
            >
              <Download size={14} /> {exportingFormat === "md" ? "Đang xuất..." : "Markdown (.md)"}
            </button>
            <button
              onClick={() => handleExport("pdf")}
              className="btn-export"
              disabled={!reportData || exportingFormat !== null}
            >
              <Download size={14} /> {exportingFormat === "pdf" ? "Đang xuất..." : "PDF (.pdf)"}
            </button>
            <button
              onClick={() => handleExport("bib")}
              className="btn-export"
              disabled={!reportData || exportingFormat !== null}
            >
              <FileCode2 size={14} /> {exportingFormat === "bib" ? "Đang xuất..." : "BibTeX (.bib)"}
            </button>
          </div>
        </div>

        {exportError && <div className="error-message">{exportError}</div>}

        <article className="markdown-body">
          {isLoading ? (
            <p className="placeholder-text">Đang tải báo cáo...</p>
          ) : error ? (
            <div className="error-message">
              {error}{" "}
              {sessionId && (
                <Link to={`/research/${sessionId}`} className="inline-link">
                  Quay lại trang tiến trình →
                </Link>
              )}
            </div>
          ) : (
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                h1: ({ children }) => {
                  const id = `${slugify(String(children))}-${headingCounter++}`;
                  return <h1 id={id}>{children}</h1>;
                },
                h2: ({ children }) => {
                  const id = `${slugify(String(children))}-${headingCounter++}`;
                  return <h2 id={id}>{children}</h2>;
                },
                h3: ({ children }) => {
                  const id = `${slugify(String(children))}-${headingCounter++}`;
                  return <h3 id={id}>{children}</h3>;
                },
                a: ({ href, children }) => {
                  if (href && href.startsWith("#cite-")) {
                    const refId = href.slice("#cite-".length);
                    const meta = citationsById.get(refId);
                    return (
                      <button
                        type="button"
                        className="citation-pill"
                        onClick={() =>
                          setActiveCitation(
                            meta || {
                              source_id: refId,
                              title: `Nguồn ${refId}`,
                              authors: [],
                              source_type: "webpage",
                            }
                          )
                        }
                        onMouseEnter={() => {
                          if (meta) setActiveCitation(meta);
                        }}
                        title={meta ? `${meta.title} (${meta.year || "n.d."})` : refId}
                      >
                        [{refId}]
                      </button>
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

        {/* Interactive Citation Popover Drawer */}
        {activeCitation && (
          <div className="citation-popover" role="region" aria-label="Thông tin nguồn trích dẫn">
            <div className="popover-header">
              <div className="popover-title-row">
                <BookOpen size={16} />
                <span className="ref-badge">{activeCitation.source_id}</span>
                <span className={`tier-badge tier-${activeCitation.tier ?? activeCitation.credibility_tier ?? 2}`}>
                  Tier {activeCitation.tier ?? activeCitation.credibility_tier ?? 2}
                </span>
              </div>
              <button
                type="button"
                className="btn-close"
                onClick={() => setActiveCitation(null)}
                aria-label="Đóng popover trích dẫn"
              >
                ×
              </button>
            </div>
            <h4>{activeCitation.title}</h4>
            <div className="popover-meta">
              {activeCitation.authors?.length > 0 && (
                <span>Tác giả: {activeCitation.authors.join(", ")}</span>
              )}
              {activeCitation.year && <span>Năm: {activeCitation.year}</span>}
              {activeCitation.doi && <span>DOI: {activeCitation.doi}</span>}
              {typeof activeCitation.citation_count === "number" && (
                <span>Trích dẫn: {activeCitation.citation_count}</span>
              )}
            </div>
            {activeCitation.content_snippet && (
              <p className="popover-snippet">{activeCitation.content_snippet}</p>
            )}
            {activeCitation.url && (
              <a
                href={activeCitation.url}
                target="_blank"
                rel="noopener noreferrer"
                className="popover-link"
              >
                Mở nguồn gốc <ExternalLink size={13} />
              </a>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
