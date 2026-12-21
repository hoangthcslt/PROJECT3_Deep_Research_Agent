/**
 * SourceCurationSheet — HITL 2 (Cần bạn xác nhận · bước 2/3)
 * Near-fullscreen sheet with search, Tier/type/year filters, sorting,
 * "Chọn gợi ý (Tier 1–2)", select/deselect all, expandable Markdown-cleaned snippets,
 * Tier tooltips, single scroll body, and sticky footer (no emojis).
 */

import { useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Search,
} from "lucide-react";
import { Badge, Button, Icon, Sheet } from "../ui";
import type { PendingInterrupt } from "../../types/research";
import {
  extractDomain,
  getSourceTypeLabel,
  getTierMeta,
  HITL_STEP_META,
} from "../../utils/labels";
import { cleanSnippet } from "../../utils/snippet";

export interface SourceCurationSheetProps {
  interrupt: PendingInterrupt;
  isSubmitting: boolean;
  actionError: string | null;
  onApprove: (approvedSourceIds: string[]) => void;
  onCancel: () => void;
}

type TierFilter = "all" | "1" | "2" | "3";
type SortBy = "tier" | "year_desc" | "citations_desc" | "ref";

export function SourceCurationSheet({
  interrupt,
  isSubmitting,
  actionError,
  onApprove,
  onCancel,
}: SourceCurationSheetProps) {
  const sources = useMemo(() => interrupt.sources || [], [interrupt.sources]);
  const [selectedIds, setSelectedIds] = useState<string[]>(() =>
    sources.map((s) => s.source_id)
  );
  const [searchTerm, setSearchTerm] = useState("");
  const [tierFilter, setTierFilter] = useState<TierFilter>("all");
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [yearFilter, setYearFilter] = useState<string>("all");
  const [sortBy, setSortBy] = useState<SortBy>("tier");
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});

  const meta = HITL_STEP_META.WAITING_SOURCE_CURATION;

  const availableYears = useMemo(() => {
    const years = new Set<number>();
    for (const s of sources) {
      if (typeof s.year === "number") years.add(s.year);
    }
    return Array.from(years).sort((a, b) => b - a);
  }, [sources]);

  const filteredSources = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    const list = sources.filter((src) => {
      const tier = src.tier ?? src.credibility_tier ?? 2;
      if (tierFilter !== "all" && String(tier) !== tierFilter) return false;
      if (typeFilter !== "all" && src.source_type !== typeFilter) return false;
      if (yearFilter !== "all" && String(src.year ?? "") !== yearFilter) return false;
      if (q) {
        const domain = (extractDomain(src.url) || "").toLowerCase();
        const hay = `${src.source_id} ${src.title} ${domain} ${(src.authors || []).join(" ")}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    return [...list].sort((a, b) => {
      if (sortBy === "tier") {
        const ta = a.tier ?? a.credibility_tier ?? 2;
        const tb = b.tier ?? b.credibility_tier ?? 2;
        if (ta !== tb) return ta - tb;
        return (b.citation_count ?? 0) - (a.citation_count ?? 0);
      }
      if (sortBy === "year_desc") {
        return (b.year ?? 0) - (a.year ?? 0);
      }
      if (sortBy === "citations_desc") {
        return (b.citation_count ?? 0) - (a.citation_count ?? 0);
      }
      return a.source_id.localeCompare(b.source_id, undefined, { numeric: true });
    });
  }, [sources, searchTerm, tierFilter, typeFilter, yearFilter, sortBy]);

  const toggleSource = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const selectRecommended = () => {
    const recommended = sources
      .filter((s) => (s.tier ?? s.credibility_tier ?? 2) <= 2)
      .map((s) => s.source_id);
    setSelectedIds(recommended.length > 0 ? recommended : sources.map((s) => s.source_id));
  };

  const isFiltered =
    searchTerm.trim() !== "" ||
    tierFilter !== "all" ||
    typeFilter !== "all" ||
    yearFilter !== "all";

  return (
    <Sheet
      dialogAriaLabel={meta.dialogAriaLabel}
      stepIndicator={meta.indicator}
      title={meta.title}
      subtitle={
        interrupt.message ||
        "Chọn các nguồn đáng tin cậy để hệ thống đọc sâu và trích xuất bằng chứng. Bỏ những nguồn nhiễu trước khi đọc."
      }
      flushBody
      toolbar={
        <div className="mws-curation-toolbar">
          <div className="mws-curation-row">
            <div className="mws-search-field">
              <span className="mws-search-field-icon">
                <Icon icon={Search} size={14} />
              </span>
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Tìm theo tiêu đề hoặc tên miền"
                aria-label="Tìm theo tiêu đề hoặc tên miền"
                className="mws-search-input"
              />
            </div>

            <div className="mws-tier-pills" role="group" aria-label="Lọc theo độ tin cậy">
              {(
                [
                  { id: "all", label: "Tất cả" },
                  { id: "1", label: "Tier 1" },
                  { id: "2", label: "Tier 2" },
                  { id: "3", label: "Tier 3" },
                ] as const
              ).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`mws-filter-chip ${tierFilter === item.id ? "is-active" : ""}`}
                  aria-pressed={tierFilter === item.id}
                  onClick={() => setTierFilter(item.id)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          <div className="mws-curation-row">
            <div className="mws-curation-selects">
              <select
                value={typeFilter}
                aria-label="Lọc theo loại tài liệu"
                className="mws-curation-select"
                onChange={(e) => setTypeFilter(e.target.value)}
              >
                <option value="all">Tất cả loại</option>
                <option value="paper">Bài báo</option>
                <option value="webpage">Trang web</option>
                <option value="uploaded_pdf">PDF tải lên</option>
              </select>

              {availableYears.length > 0 && (
                <select
                  value={yearFilter}
                  aria-label="Lọc theo năm xuất bản"
                  className="mws-curation-select"
                  onChange={(e) => setYearFilter(e.target.value)}
                >
                  <option value="all">Mọi năm</option>
                  {availableYears.map((yr) => (
                    <option key={yr} value={String(yr)}>
                      {yr}
                    </option>
                  ))}
                </select>
              )}

              <select
                value={sortBy}
                aria-label="Sắp xếp nguồn"
                className="mws-curation-select"
                onChange={(e) => setSortBy(e.target.value as SortBy)}
              >
                <option value="tier">Sắp xếp: Độ tin cậy (Tier)</option>
                <option value="year_desc">Sắp xếp: Năm mới nhất</option>
                <option value="citations_desc">Sắp xếp: Nhiều trích dẫn</option>
                <option value="ref">Sắp xếp: Mã REF</option>
              </select>
            </div>

            <div className="mws-curation-quick-actions">
              <Button variant="secondary" size="sm" onClick={selectRecommended}>
                Chọn gợi ý (Tier 1–2)
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setSelectedIds(sources.map((s) => s.source_id))}
              >
                Chọn tất cả
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setSelectedIds([])}>
                Bỏ chọn tất cả
              </Button>
            </div>
          </div>
        </div>
      }
      footerMeta={
        <>
          Đã chọn <strong>{selectedIds.length}</strong> / {sources.length} nguồn
          {isFiltered ? ` (đang hiển thị ${filteredSources.length})` : ""}
        </>
      }
      footerActions={
        <>
          <Button variant="danger-ghost" size="md" disabled={isSubmitting} onClick={onCancel}>
            Hủy phiên
          </Button>
          <Button
            variant="primary"
            size="md"
            disabled={isSubmitting}
            onClick={() => onApprove(selectedIds)}
          >
            Xác nhận đọc sâu ({selectedIds.length})
          </Button>
        </>
      }
    >
      {actionError && (
        <div className="error-message mws-error-banner mws-curation-error" role="alert">
          <Icon icon={AlertTriangle} size={16} />
          <span>{actionError}</span>
        </div>
      )}

      {filteredSources.length === 0 ? (
        <div className="mws-empty-state">
          <p>Không có nguồn nào khớp bộ lọc hiện tại. Thử xóa từ khóa hoặc chọn lại bộ lọc.</p>
        </div>
      ) : (
        <ul className="mws-curation-list">
          {filteredSources.map((src) => {
            const checked = selectedIds.includes(src.source_id);
            const tierMeta = getTierMeta(src.tier ?? src.credibility_tier ?? 2);
            const domain = extractDomain(src.url);
            const cleanedSnippet = cleanSnippet(src.content_snippet, 380);
            const isExpanded = Boolean(expandedIds[src.source_id]);
            const metaParts = [
              domain || getSourceTypeLabel(src.source_type),
              domain ? getSourceTypeLabel(src.source_type) : null,
              src.year ? String(src.year) : null,
              typeof src.citation_count === "number"
                ? `${src.citation_count.toLocaleString("vi-VN")} trích dẫn`
                : null,
            ].filter(Boolean);

            return (
              <li
                key={src.source_id}
                className={`mws-curation-item ${checked ? "is-selected" : ""}`}
              >
                <div className="mws-curation-item-main">
                  <label className="mws-curation-checkbox-wrap">
                    <input
                      type="checkbox"
                      className="mws-curation-checkbox-native"
                      checked={checked}
                      onChange={() => toggleSource(src.source_id)}
                      aria-label={`Chọn nguồn ${src.source_id}: ${src.title}`}
                    />
                    <span className="mws-curation-checkbox-visual" aria-hidden="true">
                      {checked && <Icon icon={Check} size={11} strokeWidth={2.4} />}
                    </span>
                  </label>

                  <span className="mws-curation-ref">{src.source_id}</span>

                  <div className="mws-curation-info">
                    <div className="mws-curation-title-row">
                      <span
                        className="mws-curation-title"
                        onClick={() => toggleSource(src.source_id)}
                      >
                        {src.title}
                      </span>
                    </div>
                    <div className="mws-curation-meta">{metaParts.join(" · ")}</div>
                  </div>

                  <div className="mws-curation-actions-col">
                    {cleanedSnippet && (
                      <button
                        type="button"
                        className="mws-curation-expand-btn"
                        aria-expanded={isExpanded}
                        onClick={() =>
                          setExpandedIds((prev) => ({
                            ...prev,
                            [src.source_id]: !prev[src.source_id],
                          }))
                        }
                      >
                        <span>{isExpanded ? "Thu gọn" : "Trích đoạn"}</span>
                        <Icon icon={isExpanded ? ChevronUp : ChevronDown} size={13} />
                      </button>
                    )}
                    <Badge tone={tierMeta.tone} title={tierMeta.tooltip}>
                      {tierMeta.label}
                    </Badge>
                  </div>
                </div>

                {isExpanded && cleanedSnippet && (
                  <div className="mws-curation-snippet-panel">
                    <p className="mws-curation-snippet-text">{cleanedSnippet}</p>
                    {src.url && (
                      <a
                        href={src.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mws-curation-snippet-link"
                      >
                        <span>{src.url}</span>
                        <Icon icon={ExternalLink} size={12} />
                      </a>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Sheet>
  );
}
