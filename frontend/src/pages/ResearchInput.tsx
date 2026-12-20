/**
 * ResearchInput Page — Screen 1: Research Configuration (UC-01, W5-3)
 *
 * Configures research topic, publication year range, survey depth,
 * optional PDF upload (<= 25 MB), and priority URLs.
 */

import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Calendar, Compass, Languages, Link2, Search, Sparkles, UploadCloud } from "lucide-react";
import { api } from "../services/api";
import type { OutputLanguage, ResearchGoal, ResearchStartRequest } from "../types/research";

type Depth = "quick" | "standard" | "deep";

const MAX_PDF_BYTES = 25 * 1024 * 1024;
const MAX_QUESTION_CHARS = 2000;

const DEPTH_OPTIONS: { value: Depth; label: string; description: string; loops: string }[] = [
  { value: "quick", label: "⚡ Quick", description: "Tổng quan nhanh", loops: "1 vòng" },
  { value: "standard", label: "📊 Standard", description: "So sánh & phân tích", loops: "2 vòng" },
  { value: "deep", label: "🔬 Deep", description: "Học thuật chuyên sâu", loops: "3 vòng" },
];

const GOAL_OPTIONS: { value: ResearchGoal; label: string; description: string }[] = [
  {
    value: "overview",
    label: "🌱 Nhập môn & Tổng quan",
    description: "Khái niệm nền tảng, phân loại & ứng dụng thực tế",
  },
  {
    value: "technical",
    label: "⚙️ So sánh Kỹ thuật",
    description: "Kiến trúc, SOTA & benchmark định lượng (mặc định)",
  },
  {
    value: "critical",
    label: "🧭 Phản biện & Khoảng trống",
    description: "Hạn chế, mâu thuẫn & hướng nghiên cứu mở",
  },
];

const LANGUAGE_OPTIONS: { value: OutputLanguage; label: string }[] = [
  { value: "auto", label: "🌐 Tự động" },
  { value: "vi", label: "🇻🇳 Tiếng Việt" },
  { value: "en", label: "🇬🇧 English" },
];

export default function ResearchInput() {
  const navigate = useNavigate();
  const [question, setQuestion] = useState("");
  const [depth, setDepth] = useState<Depth>("standard");
  const [researchGoal, setResearchGoal] = useState<ResearchGoal>("technical");
  const [outputLanguage, setOutputLanguage] = useState<OutputLanguage>("auto");
  const [autoApprovePlan, setAutoApprovePlan] = useState(false);
  const [yearFrom, setYearFrom] = useState<string>("2020");
  const [yearTo, setYearTo] = useState<string>("2026");
  const [urls, setUrls] = useState<string[]>([""]);
  const [files, setFiles] = useState<File[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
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
      setError("Năm bắt đầu phải nhỏ hơn hoặc bằng năm kết thúc.");
      return;
    }

    for (const file of files) {
      if (file.size > MAX_PDF_BYTES) {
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

      const response = await api.startResearch(request);
      navigate(`/research/${response.session_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đã xảy ra lỗi khi khởi tạo phiên.");
    } finally {
      setIsLoading(false);
    }
  };

  const addUrl = () => setUrls([...urls, ""]);
  const removeUrl = (index: number) => setUrls(urls.filter((_, i) => i !== index));
  const updateUrl = (index: number, value: string) => {
    const updated = [...urls];
    updated[index] = value;
    setUrls(updated);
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
    handleFilesAdded(Array.from(e.dataTransfer.files));
  };

  return (
    <div className="research-input-page">
      <div className="input-container">
        <header className="input-header">
          <Search size={34} />
          <h1>Mowsis Deep Research Agent</h1>
          <p className="subtitle">
            Agent AI tự chủ khảo sát tài liệu khoa học CNTT — No Citation, No Claim
          </p>
        </header>

        <form onSubmit={handleSubmit} className="research-form">
          {/* Query Input */}
          <div className="form-group">
            <div className="query-label-row">
              <label htmlFor="research-question">Đề tài / Câu hỏi nghiên cứu *</label>
              <span
                className={`char-counter ${question.length >= MAX_QUESTION_CHARS ? "limit-reached" : ""}`}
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
              placeholder="Ví dụ: So sánh kiến trúc và hiệu năng của LangGraph, CrewAI và AutoGen trong hệ thống Multi-Agent..."
              rows={3}
              className={`query-textarea ${questionInvalid ? "input-invalid" : ""}`}
            />
            <span className="field-hint">
              Mẹo: Giữ đề tài ngắn gọn (&lt;= 2,000 ký tự). Nếu có bài báo hoặc tài liệu dài, hãy tải tệp PDF (&lt;= 25 MB) ở bên dưới.
            </span>
          </div>

          {/* Research Goal Selector */}
          <div className="form-group">
            <label>
              <Compass size={16} /> Mục tiêu khảo sát
            </label>
            <div className="goal-selector">
              {GOAL_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className={`depth-card goal-card ${researchGoal === opt.value ? "active" : ""}`}
                  onClick={() => setResearchGoal(opt.value)}
                >
                  <span className="depth-label">{opt.label}</span>
                  <span className="depth-desc">{opt.description}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Depth Selector */}
          <div className="form-group">
            <label>Độ sâu khảo sát</label>
            <div className="depth-selector">
              {DEPTH_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className={`depth-card ${depth === opt.value ? "active" : ""}`}
                  onClick={() => setDepth(opt.value)}
                >
                  <span className="depth-label">{opt.label}</span>
                  <span className="depth-desc">{opt.description}</span>
                  <span className="depth-loops">{opt.loops}</span>
                </button>
              ))}
            </div>
            <label className="auto-approve-toggle">
              <input
                type="checkbox"
                checked={autoApprovePlan}
                onChange={(e) => setAutoApprovePlan(e.target.checked)}
              />
              <span>Tự động duyệt kế hoạch (bỏ qua bước dừng HITL 1)</span>
            </label>
          </div>

          {/* Output Language Selector (v1.1 P4 — Option A) */}
          <div className="form-group">
            <label>
              <Languages size={16} /> Ngôn ngữ báo cáo
            </label>
            <div className="lang-selector">
              {LANGUAGE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className={`lang-pill-btn ${outputLanguage === opt.value ? "active" : ""}`}
                  onClick={() => setOutputLanguage(opt.value)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {/* Publication Year Range */}
          <div className="form-group">
            <label>
              <Calendar size={16} /> Khoảng năm xuất bản (tùy chọn)
            </label>
            <div className="year-range-row">
              <input
                type="number"
                min={1950}
                max={2100}
                value={yearFrom}
                onChange={(e) => setYearFrom(e.target.value)}
                placeholder="Từ năm (vd: 2020)"
                aria-label="Từ năm"
              />
              <span className="year-sep">→</span>
              <input
                type="number"
                min={1950}
                max={2100}
                value={yearTo}
                onChange={(e) => setYearTo(e.target.value)}
                placeholder="Đến năm (vd: 2026)"
                aria-label="Đến năm"
              />
            </div>
          </div>

          {/* PDF Upload */}
          <div className="form-group">
            <label>
              <UploadCloud size={16} /> Tải lên tài liệu PDF nền tảng (tối đa 25 MB)
            </label>
            <div
              className="pdf-dropzone"
              onDrop={handleFileDrop}
              onDragOver={(e) => e.preventDefault()}
            >
              <p>
                Kéo thả tệp PDF hoặc{" "}
                <label htmlFor="pdf-input" className="browse-link">
                  bấm để chọn
                </label>
              </p>
              <input
                id="pdf-input"
                type="file"
                accept=".pdf,application/pdf"
                multiple
                style={{ display: "none" }}
                onChange={(e) => {
                  if (e.target.files) {
                    handleFilesAdded(Array.from(e.target.files));
                  }
                }}
              />
            </div>
            {files.length > 0 && (
              <div className="file-chips">
                {files.map((f, i) => (
                  <span key={`${f.name}-${i}`} className="file-chip">
                    📄 {f.name} ({(f.size / 1024).toFixed(0)} KB)
                    <button
                      type="button"
                      onClick={() => setFiles(files.filter((_, j) => j !== i))}
                      aria-label={`Xóa ${f.name}`}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* URL Inputs */}
          <div className="form-group">
            <label>
              <Link2 size={16} /> URL ưu tiên (tùy chọn)
            </label>
            {urls.map((url, i) => (
              <div key={i} className="url-input-row">
                <input
                  type="url"
                  value={url}
                  onChange={(e) => updateUrl(i, e.target.value)}
                  placeholder="https://arxiv.org/abs/..."
                />
                {urls.length > 1 && (
                  <button type="button" onClick={() => removeUrl(i)} className="btn-remove">
                    ×
                  </button>
                )}
              </div>
            ))}
            <button type="button" onClick={addUrl} className="btn-add-url">
              + Thêm URL
            </button>
          </div>

          {error && <div className="error-message">{error}</div>}

          <button type="submit" className="btn-start" disabled={isLoading}>
            <Sparkles size={20} />
            {isLoading ? "Đang khởi tạo phiên..." : "Bắt đầu nghiên cứu"}
          </button>
        </form>
      </div>
    </div>
  );
}
