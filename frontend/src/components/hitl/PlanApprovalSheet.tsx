/**
 * PlanApprovalSheet — HITL 1 (Cần bạn xác nhận · bước 1/3)
 * Uses shared near-fullscreen Sheet, zero emojis, clean text buttons in sticky footer.
 */

import { useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Plus,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Badge, Button, Icon, Sheet } from "../ui";
import type { PendingInterrupt, ResearchSubQuestion } from "../../types/research";
import { HITL_STEP_META, RESEARCH_GOAL_LABELS } from "../../utils/labels";

export interface PlanApprovalSheetProps {
  interrupt: PendingInterrupt;
  researchQuestion: string;
  isSubmitting: boolean;
  actionError: string | null;
  onApprove: () => void;
  onModify: (plan: ResearchSubQuestion[]) => void;
  onReplan: (feedback: string) => void;
  onCancel: () => void;
}

export function PlanApprovalSheet({
  interrupt,
  researchQuestion,
  isSubmitting,
  actionError,
  onApprove,
  onModify,
  onReplan,
  onCancel,
}: PlanApprovalSheetProps) {
  const [editablePlan, setEditablePlan] = useState<ResearchSubQuestion[]>(() =>
    (interrupt.plan || []).map((sq) => ({ ...sq }))
  );
  const [showReplanBox, setShowReplanBox] = useState(false);
  const [replanFeedback, setReplanFeedback] = useState("");

  const meta = HITL_STEP_META.WAITING_PLAN_APPROVAL;
  const usedReplans = interrupt.replan_count ?? 0;
  const maxReplans = interrupt.max_replans ?? 1;
  const replanExhausted = usedReplans >= maxReplans;

  return (
    <Sheet
      dialogAriaLabel={meta.dialogAriaLabel}
      stepIndicator={meta.indicator}
      title={meta.title}
      subtitle={
        interrupt.message ||
        "Xem xét, thêm/xóa hoặc sửa các câu hỏi phụ (từ 3 đến 5 câu hỏi) trước khi tìm kiếm."
      }
      footerMeta={`${editablePlan.length} câu hỏi phụ (yêu cầu 3–5 câu)`}
      footerActions={
        <>
          <Button variant="danger-ghost" size="md" disabled={isSubmitting} onClick={onCancel}>
            Hủy phiên
          </Button>
          <Button
            variant="secondary"
            size="md"
            disabled={isSubmitting}
            onClick={() => onModify(editablePlan)}
          >
            Lưu chỉnh sửa & Tiếp tục
          </Button>
          <Button variant="primary" size="md" disabled={isSubmitting} onClick={onApprove}>
            Phê duyệt nguyên bản
          </Button>
        </>
      }
    >
      {interrupt.scope_warning && (
        <div className="scope-warning-banner mws-alert-banner mws-alert-banner--warning" role="alert">
          <Icon icon={AlertTriangle} size={16} />
          <div>
            <strong>Cảnh báo phạm vi lĩnh vực:</strong> {interrupt.scope_warning}
          </div>
        </div>
      )}

      {(interrupt.domain || interrupt.research_goal || interrupt.normalized_topic) && (
        <div className="mws-plan-meta">
          <div className="mws-plan-badges">
            {interrupt.domain && (
              <Badge tone="accent" pill>
                Lĩnh vực: {interrupt.domain}
              </Badge>
            )}
            {interrupt.research_goal && (
              <Badge tone="neutral" pill>
                Mục tiêu:{" "}
                {RESEARCH_GOAL_LABELS[interrupt.research_goal] || interrupt.research_goal}
              </Badge>
            )}
          </div>
          {interrupt.normalized_topic &&
            interrupt.normalized_topic.trim() !== researchQuestion.trim() && (
              <div className="mws-plan-normalized">
                Chủ đề chuẩn hóa: <strong>{interrupt.normalized_topic}</strong>
              </div>
            )}
        </div>
      )}

      <div className="plan-editor-list mws-plan-list">
        {editablePlan.map((sq, idx) => (
          <div key={sq.id || idx} className="mws-plan-item">
            <div className="plan-editor-row mws-plan-row">
              <span className="mws-plan-index">{idx + 1}.</span>
              <input
                type="text"
                value={sq.question}
                onChange={(e) => {
                  const value = e.target.value;
                  setEditablePlan((prev) =>
                    prev.map((item, j) => (j === idx ? { ...item, question: value } : item))
                  );
                }}
                placeholder="Câu hỏi phụ bằng tiếng Anh học thuật..."
                aria-label={`Câu hỏi phụ ${idx + 1}`}
                className="mws-input-control"
              />
              <select
                value={sq.target_source}
                aria-label={`Nguồn tìm kiếm câu hỏi ${idx + 1}`}
                className="mws-select-control"
                onChange={(e) => {
                  const target = e.target.value as "academic" | "web";
                  setEditablePlan((prev) =>
                    prev.map((item, j) =>
                      j === idx ? { ...item, target_source: target } : item
                    )
                  );
                }}
              >
                <option value="academic">Học thuật</option>
                <option value="web">Trang web</option>
              </select>
              <Button
                variant="danger-ghost"
                size="sm"
                iconOnly
                disabled={editablePlan.length <= 3}
                onClick={() =>
                  setEditablePlan((prev) => prev.filter((_, j) => j !== idx))
                }
                aria-label={`Xóa câu hỏi ${idx + 1}`}
                title="Xóa câu hỏi"
              >
                <Icon icon={Trash2} size={14} />
              </Button>
            </div>
            {sq.rationale && sq.rationale.trim() && (
              <div className="plan-rationale mws-plan-rationale">
                <strong>Mục đích:</strong> {sq.rationale}
              </div>
            )}
          </div>
        ))}
      </div>

      {editablePlan.length < 5 && (
        <div className="mws-plan-add-row">
          <Button
            variant="ghost"
            size="sm"
            leftIcon={<Icon icon={Plus} size={14} />}
            onClick={() =>
              setEditablePlan((prev) => [
                ...prev,
                {
                  id: `sq_${prev.length + 1}`,
                  question: "",
                  target_source: "academic",
                  status: "pending",
                  rationale: "",
                },
              ])
            }
          >
            Thêm câu hỏi phụ ({editablePlan.length}/5)
          </Button>
        </div>
      )}

      {/* Collapsible 1-shot AI Replan */}
      <div className="mws-replan-box">
        <button
          type="button"
          className="replan-toggle-btn mws-replan-toggle"
          disabled={replanExhausted || isSubmitting}
          aria-expanded={showReplanBox}
          onClick={() => setShowReplanBox((prev) => !prev)}
        >
          <Icon icon={Sparkles} size={14} />
          <span>
            Chưa rõ cách sửa? Nhờ AI đề xuất lại theo hướng khác (tối đa {maxReplans} lần)
            {replanExhausted ? ` — Đã dùng ${usedReplans}/${maxReplans}` : ""}
          </span>
          {!replanExhausted && (
            <Icon icon={showReplanBox ? ChevronUp : ChevronDown} size={14} />
          )}
        </button>

        {showReplanBox && !replanExhausted && (
          <div className="mws-replan-content">
            <textarea
              rows={2}
              value={replanFeedback}
              onChange={(e) => setReplanFeedback(e.target.value)}
              placeholder="Ví dụ: Tập trung nhiều hơn vào ứng dụng thực tế tại doanh nghiệp và giảm bớt phần toán lý thuyết..."
              className="mws-textarea replan-textarea"
            />
            <div>
              <Button
                variant="secondary"
                size="sm"
                disabled={isSubmitting}
                onClick={() => onReplan(replanFeedback)}
              >
                Đề xuất lại kế hoạch ({usedReplans}/{maxReplans})
              </Button>
            </div>
          </div>
        )}
      </div>

      {actionError && (
        <div className="error-message mws-error-banner" role="alert">
          <Icon icon={AlertTriangle} size={16} />
          <span>{actionError}</span>
        </div>
      )}
    </Sheet>
  );
}
