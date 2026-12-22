/**
 * ResearchInput Page — Screen 1: Research Configuration (UC-01)
 *
 * Calm, left-aligned layout with focal topic textarea, segmented controls,
 * collapsible Advanced Options (default closed with live summary), properly centered
 * PDF dropzone, and sticky bottom CTA bar.
 */

import { useRef, useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronRight,
  FileText,
  Plus,
  UploadCloud,
  X,
} from "lucide-react";
import { Button, Icon, SegmentedControl, type SegmentedOption } from "../components/ui";
import { api } from "../services/api";
import type { OutputLanguage, ResearchGoal, ResearchStartRequest } from "../types/research";
import { formatFileSize, RESEARCH_GOAL_LABELS } from "../utils/labels";
import {
  loadLastResearchDraft,
  saveLastResearchDraft,
  type ResearchDepth,
  type ResearchInputLocationState,
} from "../utils/researchDraft";

type Depth = ResearchDepth;

const MAX_PDF_BYTES = 25 * 1024 * 1024;
const MAX_QUESTION_CHARS = 2000;

const GOAL_OPTIONS: readonly SegmentedOption<ResearchGoal>[] = [
  {
    value: "overview",
    label: "Nhập môn & Tổng quan",
    description: "Khái niệm nền tảng, ứng dụng",
  },
  {
    value: "technical",
    label: "So sánh Kỹ thuật",
    description: "Kiến trúc, SOTA, benchmark",
  },
  {
    value: "critical",
    label: "Phản biện & Khoảng trống",
    description: "Hạn chế, mâu thuẫn, hướng mở",
  },
] as const;

const DEPTH_OPTIONS: readonly SegmentedOption<Depth>[] = [
  { value: "quick", label: "Quick", description: "Tổng quan nhanh, ~1 vòng" },
  { value: "standard", label: "Standard", description: "So sánh và phân tích, ~2 vòng" },
  { value: "deep", label: "Deep", description: "Chuyên sâu, ~3 vòng" },
] as const;

const DEPTH_LABELS: Record<Depth, string> = {
  quick: "Quick",
  standard: "Standard",
  deep: "Deep",
};

const LANGUAGE_OPTIONS: readonly SegmentedOption<OutputLanguage>[] = [
  { value: "auto", label: "Tự động" },
  { value: "vi", label: "Tiếng Việt" },
  { value: "en", label: "English" },
] as const;

const LANGUAGE_SUMMARY: Record<OutputLanguage, string> = {
  auto: "ngôn ngữ tự động",
  vi: "Tiếng Việt",
  en: "English",
};

export default function ResearchInput() {
  const navigate = useNavigate();
  const location = useLocation();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const navState = (location.state as ResearchInputLocationState | null) ?? null;
  const restoredDraft = navState?.restoreDraft ? loadLastResearchDraft() : null;

  const [question, setQuestion] = useState(restoredDraft?.question ?? "");
  const [depth, setDepth] = useState<Depth>(restoredDraft?.depth ?? "standard");
  const [researchGoal, setResearchGoal] = useState<ResearchGoal>(
    restoredDraft?.researchGoal ?? "technical"
  );
  const [outputLanguage, setOutputLanguage] = useState<OutputLanguage>(
    restoredDraft?.outputLanguage ?? "auto"
  );
  const [autoApprovePlan, setAutoApprovePlan] = useState(restoredDraft?.autoApprovePlan ?? false);
  const [yearFrom, setYearFrom] = useState<string>(restoredDraft?.yearFrom ?? "2020");
  const [yearTo, setYearTo] = useState<string>(restoredDraft?.yearTo ?? "2026");
  const [urls, setUrls] = useState<string[]>(restoredDraft?.urls ?? [""]);
  const [files, setFiles] = useState<File[]>([]);
  const [advancedOpen, setAdvancedOpen] = useState(Boolean(navState?.openAdvanced));
  const [isDragging, setIsDragging] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(navState?.notice ?? "");
  const [questionInvalid, setQuestionInvalid] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (trimmed.length < 5) {
      setQuestionInvalid(true);
      setError("Đề tài nghiên cứu không được để trống (tối thiểu 5 ký tự).");
      return;
    }
    if (trimmed.length > MAX_QUESTION_CHARS) {
      setQuestionInvalid(true);
      setError(
        `Đề tài vượt quá ${MAX_QUESTION_CHARS} ký tự. Hãy tóm tắt ngắn gọn và tải tài liệu dài dưới dạng PDF (<= 25 MB).`
      );
      return;
    }

    const parsedFrom = yearFrom.trim() ? Number(yearFrom) : null;
    const parsedTo = yearTo.trim() ? Number(yearTo) : null;
    if (parsedFrom && parsedTo && parsedFrom > parsedTo) {
      setAdvancedOpen(true);
      setError("Năm bắt đầu phải nhỏ hơn hoặc bằng năm kết thúc.");
      return;
    }

    for (const file of files) {
      if (file.size > MAX_PDF_BYTES) {
        setAdvancedOpen(true);
        setError(`Tệp "${file.name}" vượt quá giới hạn 25 MB.`);
        return;
      }
    }

    setIsLoading(true);
    setQuestionInvalid(false);
    setError("");

    try {
      // Upload-first (v1.1 P2): send PDFs before /start so Planner sees their structural preview on loop 0.
      const uploadedFileIds: string[] = [];
      for (const file of files) {
        const uploaded = await api.uploadPdf(file);
        uploadedFileIds.push(uploaded.file_id);
      }

      const request: ResearchStartRequest = {
        question: trimmed,
        depth,
        year_from: parsedFrom,
        year_to: parsedTo,
        urls: urls.map((u) => u.trim()).filter(Boolean),
        uploaded_file_ids: uploadedFileIds,
        research_goal: researchGoal,
        auto_approve_plan: autoApprovePlan,
        output_language: outputLanguage,
      };

      saveLastResearchDraft({
        question: trimmed,
        depth,
        researchGoal,
        outputLanguage,
        autoApprovePlan,
        yearFrom,
        yearTo,
        urls,
      });

      const response = await api.startResearch(request);
      navigate(`/research/${response.session_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đã xảy ra lỗi khi khởi tạo phiên.");
    } finally {
      setIsLoading(false);
    }
  };

  const addUrl = () => setUrls((prev) => [...prev, ""]);
  const removeUrl = (index: number) =>
    setUrls((prev) => prev.filter((_, i) => i !== index));
  const updateUrl = (index: number, value: string) => {
    setUrls((prev) => prev.map((item, i) => (i === index ? value : item)));
  };

  const handleFilesAdded = (incoming: File[]) => {
    const valid: File[] = [];
    for (const file of incoming) {
      if (!file.name.toLowerCase().endsWith(".pdf")) {
        setError(`Tệp "${file.name}" không phải định dạng PDF.`);
        continue;
      }
      if (file.size > MAX_PDF_BYTES) {
        setError(`Tệp "${file.name}" vượt quá giới hạn 25 MB.`);
        continue;
      }
      valid.push(file);
    }
    if (valid.length > 0) {
      setError("");
      setFiles((prev) => [...prev, ...valid]);
    }
  };

  const handleFileDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    handleFilesAdded(Array.from(e.dataTransfer.files));
  };

  const activeUrlCount = urls.map((u) => u.trim()).filter(Boolean).length;
  const advancedSummaryParts: string[] = [];
  if (yearFrom.trim() || yearTo.trim()) {
    advancedSummaryParts.push(`năm ${yearFrom.trim() || "..."} đến ${yearTo.trim() || "..."}`);
  }
  advancedSummaryParts.push(files.length > 0 ? `${files.length} PDF` : "chưa có PDF");
  if (activeUrlCount > 0) {
    advancedSummaryParts.push(`${activeUrlCount} URL ưu tiên`);
  }
  if (autoApprovePlan) {
    advancedSummaryParts.push("tự duyệt kế hoạch");
  }
  const advancedSummary = advancedSummaryParts.join(", ");

  const footerSummary = `${RESEARCH_GOAL_LABELS[researchGoal]}, ${DEPTH_LABELS[depth]}, ${LANGUAGE_SUMMARY[outputLanguage]}`;

  return (
    <form onSubmit={handleSubmit} className="mws-input-page" noValidate>
      <div className="mws-input-body">
        <header className="mws-input-header">
          <h1 className="mws-input-title">Nghiên cứu mới</h1>
          <p className="mws-input-subtitle">
            Nhập đề tài, hệ thống sẽ tìm, đọc và tổng hợp tài liệu khoa học CNTT. Mỗi luận điểm trong
            báo cáo đều có trích dẫn kiểm chứng.
          </p>
        </header>

        <div className="mws-input-form">
          {/* Primary Topic Textarea */}
          <div className="mws-field">
            <div className="mws-field-top">
              <label htmlFor="research-question" className="mws-field-label">
                Đề tài hoặc câu hỏi nghiên cứu
              </label>
              <span
                className={`char-counter mws-char-counter ${
                  question.length >= MAX_QUESTION_CHARS ? "limit-reached" : ""
                }`}
              >
                {question.length} / {MAX_QUESTION_CHARS}
              </span>
            </div>
            <textarea
              id="research-question"
              value={question}
              maxLength={MAX_QUESTION_CHARS}
              onChange={(e) => {
                setQuestion(e.target.value);
                if (questionInvalid && e.target.value.trim().length >= 5) {
                  setQuestionInvalid(false);
                }
              }}
              placeholder="Ví dụ: So sánh kiến trúc và hiệu năng của LangGraph, CrewAI và AutoGen trong hệ thống multi-agent"
              rows={4}
              className={`mws-textarea ${questionInvalid ? "input-invalid" : ""}`}
            />
            <span className="mws-field-hint">
              Giữ đề tài ngắn gọn (≤ 2.000 ký tự). Tài liệu dài có thể tải dưới dạng PDF trong Tùy
              chọn nâng cao.
            </span>
          </div>

          {/* Research Goal — Segmented Control */}
          <div className="mws-field">
            <span className="mws-field-label">Mục tiêu khảo sát</span>
            <SegmentedControl
              ariaLabel="Mục tiêu khảo sát"
              options={GOAL_OPTIONS}
              value={researchGoal}
              onChange={setResearchGoal}
              block
            />
          </div>

          {/* Depth — Segmented Control */}
          <div className="mws-field">
            <span className="mws-field-label">Độ sâu</span>
            <SegmentedControl
              ariaLabel="Độ sâu khảo sát"
              options={DEPTH_OPTIONS}
              value={depth}
              onChange={setDepth}
              block
            />
          </div>

          {/* Output Language — Compact Segmented Control */}
          <div className="mws-field">
            <span className="mws-field-label">Ngôn ngữ báo cáo</span>
            <div>
              <SegmentedControl
                ariaLabel="Ngôn ngữ báo cáo"
                options={LANGUAGE_OPTIONS}
                value={outputLanguage}
                onChange={setOutputLanguage}
                compact
              />
            </div>
          </div>

          {/* Collapsible Advanced Options (default closed) */}
          <section className="mws-advanced-section">
            <button
              type="button"
              className="mws-advanced-toggle"
              aria-expanded={advancedOpen}
              aria-controls="advanced-options-panel"
              onClick={() => setAdvancedOpen((prev) => !prev)}
            >
              <Icon icon={advancedOpen ? ChevronDown : ChevronRight} size={16} />
              <span>Tùy chọn nâng cao</span>
              <span className="mws-advanced-summary">{advancedSummary}</span>
            </button>

            {advancedOpen && (
              <div id="advanced-options-panel" className="mws-advanced-content">
                {/* Year Range */}
                <div className="mws-field">
                  <span className="mws-field-label">Khoảng năm xuất bản</span>
                  <div className="mws-year-row">
                    <input
                      type="number"
                      min={1950}
                      max={2100}
                      value={yearFrom}
                      onChange={(e) => setYearFrom(e.target.value)}
                      placeholder="Từ năm (vd: 2020)"
                      aria-label="Từ năm"
                      className="mws-input-control mws-input-control--mono"
                    />
                    <span className="mws-year-sep">đến</span>
                    <input
                      type="number"
                      min={1950}
                      max={2100}
                      value={yearTo}
                      onChange={(e) => setYearTo(e.target.value)}
                      placeholder="Đến năm (vd: 2026)"
                      aria-label="Đến năm"
                      className="mws-input-control mws-input-control--mono"
                    />
                  </div>
                </div>

                {/* PDF Upload Dropzone */}
                <div className="mws-field">
                  <span className="mws-field-label">Tài liệu PDF nền tảng (tối đa 25 MB)</span>
                  <div
                    role="button"
                    tabIndex={0}
                    className={`mws-dropzone ${isDragging ? "is-dragging" : ""}`}
                    onClick={() => fileInputRef.current?.click()}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        fileInputRef.current?.click();
                      }
                    }}
                    onDrop={handleFileDrop}
                    onDragOver={(e) => {
                      e.preventDefault();
                      if (!isDragging) setIsDragging(true);
                    }}
                    onDragLeave={() => setIsDragging(false)}
                  >
                    <span className="mws-dropzone-icon" aria-hidden="true">
                      <Icon icon={UploadCloud} size={18} />
                    </span>
                    <p className="mws-dropzone-text">
                      Kéo thả tệp PDF vào đây hoặc{" "}
                      <span className="mws-dropzone-link">chọn tệp từ máy</span>
                    </p>
                    <span className="mws-dropzone-sub">
                      Định dạng PDF, dung lượng tối đa 25 MB mỗi tệp
                    </span>
                    <input
                      ref={fileInputRef}
                      id="pdf-input"
                      type="file"
                      accept=".pdf,application/pdf"
                      multiple
                      style={{ display: "none" }}
                      onChange={(e) => {
                        if (e.target.files) {
                          handleFilesAdded(Array.from(e.target.files));
                        }
                        e.target.value = "";
                      }}
                    />
                  </div>

                  {files.length > 0 && (
                    <div className="mws-file-list">
                      {files.map((f, i) => (
                        <div key={`${f.name}-${i}`} className="mws-file-item">
                          <div className="mws-file-meta">
                            <Icon icon={FileText} size={15} />
                            <span className="mws-file-name" title={f.name}>
                              {f.name}
                            </span>
                            <span className="mws-file-size">{formatFileSize(f.size)}</span>
                          </div>
                          <Button
                            variant="ghost"
                            size="sm"
                            iconOnly
                            onClick={() => setFiles((prev) => prev.filter((_, j) => j !== i))}
                            aria-label={`Xóa ${f.name}`}
                          >
                            <Icon icon={X} size={14} />
                          </Button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Priority URLs */}
                <div className="mws-field">
                  <span className="mws-field-label">URL ưu tiên</span>
                  <div className="mws-url-list">
                    {urls.map((url, i) => (
                      <div key={i} className="mws-url-row">
                        <input
                          type="url"
                          value={url}
                          onChange={(e) => updateUrl(i, e.target.value)}
                          placeholder="https://arxiv.org/abs/..."
                          aria-label={`URL ưu tiên ${i + 1}`}
                          className="mws-input-control mws-input-control--mono"
                        />
                        {urls.length > 1 && (
                          <Button
                            variant="ghost"
                            size="sm"
                            iconOnly
                            onClick={() => removeUrl(i)}
                            aria-label={`Xóa URL ${i + 1}`}
                          >
                            <Icon icon={X} size={14} />
                          </Button>
                        )}
                      </div>
                    ))}
                  </div>
                  <div>
                    <Button
                      variant="ghost"
                      size="sm"
                      leftIcon={<Icon icon={Plus} size={14} />}
                      onClick={addUrl}
                    >
                      Thêm URL
                    </Button>
                  </div>
                </div>

                {/* Auto-approve plan custom checkbox */}
                <label className="mws-checkbox-row">
                  <input
                    type="checkbox"
                    className="mws-checkbox-input"
                    checked={autoApprovePlan}
                    onChange={(e) => setAutoApprovePlan(e.target.checked)}
                  />
                  <span className="mws-checkbox-box" aria-hidden="true">
                    {autoApprovePlan && <Icon icon={Check} size={11} strokeWidth={2.4} />}
                  </span>
                  <span>
                    Tự động duyệt kế hoạch
                    <span className="mws-checkbox-hint">
                      Bỏ qua bước tạm dừng duyệt kế hoạch (bước 1/3) và chuyển thẳng sang tìm nguồn.
                    </span>
                  </span>
                </label>
              </div>
            )}
          </section>

          {error && (
            <div className="error-message mws-error-banner" role="alert">
              <Icon icon={AlertTriangle} size={16} />
              <span>{error}</span>
            </div>
          )}
        </div>
      </div>

      {/* Sticky Bottom Action Bar */}
      <footer className="mws-input-footer">
        <div className="mws-input-footer-inner">
          <span className="mws-input-footer-summary">{footerSummary}</span>
          <Button type="submit" variant="primary" size="lg" disabled={isLoading}>
            {isLoading ? "Đang khởi tạo phiên..." : "Bắt đầu nghiên cứu"}
          </Button>
        </div>
      </footer>
    </form>
  );
}
