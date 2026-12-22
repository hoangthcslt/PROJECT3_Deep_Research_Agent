"""Part 4: Experimental Evaluation, Benchmark & Ablation Study (Slides 26-31).

Uses real measured numbers from `evaluation/W6_EVALUATION_REPORT.md` (45/45 completed runs)
and high-DPI charts from `report/weekly/images_week8/`.
Follows AGENTS.md Rule 8 strictly: distinguishes achieved targets vs honest limitations.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from theme import (
    BG_CARD,
    BORDER_GRAY,
    FONT_MAIN,
    HUST_GOLD,
    HUST_GOLD_SOFT,
    HUST_RED,
    HUST_RED_DARK,
    HUST_RED_SOFT,
    INK_DARK,
    INK_MUTED,
    LAYOUT_CONTENT,
    LAYOUT_DIVIDER,
    SLIDE_ROOT,
    TEAL_ACCENT,
    TEAL_SOFT,
    WHITE,
    TemplateBundle,
    add_header_title,
    add_pill_badge,
    add_rect,
    add_slide,
    add_slide_number,
    add_textbox,
)

REPO_ROOT = SLIDE_ROOT.parent.parent
IMG_W8 = REPO_ROOT / "report" / "weekly" / "images_week8"


def _add_fitted_picture(
    slide,
    img_path: Path,
    box_left: float,
    box_top: float,
    box_w: float,
    box_h: float,
    *,
    pad: float = 0.04,
    frame_border: RGBColor | None = BORDER_GRAY,
) -> None:
    if frame_border is not None:
        add_rect(
            slide,
            left=box_left,
            top=box_top,
            width=box_w,
            height=box_h,
            fill=WHITE,
            border=frame_border,
            border_pt=0.85,
            rounded=True,
            corner_radius=0.04,
        )
    avail_w = box_w - 2 * pad
    avail_h = box_h - 2 * pad
    with Image.open(img_path) as im:
        iw, ih = im.size
    aspect = iw / ih

    if avail_w / avail_h > aspect:
        draw_h = avail_h
        draw_w = draw_h * aspect
    else:
        draw_w = avail_w
        draw_h = draw_w / aspect

    left = box_left + (box_w - draw_w) / 2
    top = box_top + (box_h - draw_h) / 2
    slide.shapes.add_picture(str(img_path), Inches(left), Inches(top), width=Inches(draw_w), height=Inches(draw_h))


def _style_cell(
    cell,
    text: str,
    *,
    font_size: float = 11.0,
    bold: bool = False,
    color: RGBColor = INK_DARK,
    fill: RGBColor | None = None,
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.07)
    cell.margin_right = Inches(0.07)
    cell.margin_top = Inches(0.03)
    cell.margin_bottom = Inches(0.03)
    if fill is not None:
        cell.fill.solid()
        cell.fill.fore_color.rgb = fill
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = 1.10
    run = p.add_run()
    run.text = text
    run.font.name = FONT_MAIN
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color


def build_section4_divider(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 26: Section 04 Divider."""
    slide = add_slide(bundle.prs, LAYOUT_DIVIDER, clear_placeholders=True)

    add_pill_badge(
        slide, left=4.15, top=2.12, width=1.70, height=0.40,
        text="PHẦN 04", fill=HUST_GOLD, text_color=INK_DARK, font_size=13.0,
    )
    add_textbox(
        slide, left=1.20, top=2.70, width=7.60, height=1.55,
        text="Đánh giá Thực nghiệm,\nBenchmark & Ablation Study",
        font_size=33, bold=True, color=WHITE,
        align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.22,
    )
    add_rect(slide, left=4.20, top=4.42, width=1.60, height=0.05, fill=HUST_GOLD)
    add_textbox(
        slide, left=0.90, top=4.68, width=8.20, height=0.60,
        text="45 lượt chạy thực tế  ·  Hiệu chỉnh Claude Judge  ·  30 Runs (10 TC × 3)  ·  Ablation 3 lõi",
        font_size=14.0, color=WHITE, align=PP_ALIGN.CENTER,
    )
    add_slide_number(slide, slide_num, color=WHITE)


def build_eval_protocol_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 27: Evaluation Setup, Metrics & 10 Benchmark Test Cases."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "4.1 Thiết lập Thực nghiệm & Bộ 10 Benchmark Test Cases")

    # Top 3 setup highlight cards
    top_cards = [
        ("AGENT & JUDGE ĐỘC LẬP", "Agent: Gemini 2.5 Flash (Embed 768d)\nJudge: Claude Sonnet (độc lập, chống tự chấm)", HUST_RED),
        ("QUY MÔ THỰC NGHIỆM", "30 runs chính thức (10 TC × 3 lượt) + 15 runs Ablation = 45/45 COMPLETED (0 lỗi)", HUST_GOLD),
        ("5 BỘ CHỈ SỐ ĐỊNH LƯỢNG", "Citation Validity · Faithfulness · SRR · ANL (vòng lặp) · Độ trễ & Chi phí USD", TEAL_ACCENT),
    ]
    cw = 2.98
    gap = 0.18
    for idx, (title, body, accent) in enumerate(top_cards):
        x = 0.35 + idx * (cw + gap)
        add_rect(
            slide, left=x, top=0.90, width=cw, height=1.18,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=0.9, rounded=True, corner_radius=0.07,
        )
        add_rect(slide, left=x, top=0.90, width=cw, height=0.08, fill=accent)
        add_textbox(
            slide, left=x + 0.12, top=1.03, width=cw - 0.24, height=0.26,
            text=title, font_size=11.0, bold=True, color=accent,
        )
        add_textbox(
            slide, left=x + 0.12, top=1.30, width=cw - 0.24, height=0.72,
            text=body, font_size=11.0, color=INK_DARK, line_spacing=1.18,
        )

    # Compact 10-TC table grouped cleanly into 5 rows (2 TCs per row for huge readability!)
    rows = [
        ("Nhóm bài toán", "Mã TC", "Mô tả kịch bản kiểm thử (Song ngữ Việt – Anh)", "Vòng"),
        ("Dễ · Tổng quan", "TC01, TC02", "So sánh LangGraph/CrewAI/AutoGen (2025) · Multi-Head Attention trong Transformer", "1–2"),
        ("Trung bình · So sánh", "TC03, TC04", "DPO vs PPO trong LLM Alignment · Qdrant vs Milvus quy mô 10M vectors", "2"),
        ("Khó · Liên ngành / Deep", "TC05, TC06", "PINNs mô phỏng huyết động học · Tác động EU AI Act 2024 tới startup AI VN", "2–3"),
        ("PDF & Fact-Check", "TC07, TC08, TC09", "Đánh giá tính mới PDF (AHG-RAG) · Xác thực chi phí DeepSeek-V3 · Bảng PDF NovaCore X200", "1–2"),
        ("Đối kháng (Zero-Data)", "TC10", "Mamba kết hợp Lượng tử Hấp dẫn (2025) — không có nghiên cứu: bắt buộc từ chối bịa đặt", "2"),
    ]
    tbl_shape = slide.shapes.add_table(len(rows), 4, Inches(0.35), Inches(2.24), Inches(9.30), Inches(3.84))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(1.88)
    tbl.columns[1].width = Inches(1.42)
    tbl.columns[2].width = Inches(5.30)
    tbl.columns[3].width = Inches(0.70)

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            if r_idx == 0:
                _style_cell(cell, val, font_size=11.5, bold=True, color=WHITE, fill=HUST_RED)
            else:
                bg = HUST_RED_SOFT if r_idx == 5 else (BG_CARD if r_idx % 2 == 1 else WHITE)
                if c_idx == 1:
                    _style_cell(cell, val, font_size=11.2, bold=True, color=HUST_RED_DARK, fill=bg)
                elif c_idx == 3:
                    _style_cell(cell, val, font_size=11.2, bold=True, color=INK_DARK, fill=bg, align=PP_ALIGN.CENTER)
                elif c_idx == 0:
                    _style_cell(cell, val, font_size=11.2, bold=True, color=INK_DARK, fill=bg)
                else:
                    _style_cell(cell, val, font_size=11.2, bold=False, color=INK_DARK, fill=bg)

    add_rect(
        slide, left=0.35, top=6.22, width=9.30, height=0.50,
        fill=TEAL_SOFT, border=BORDER_GRAY, border_pt=0.8, rounded=True, corner_radius=0.14,
    )
    add_textbox(
        slide, left=0.48, top=6.26, width=9.05, height=0.42,
        text="Tiêu chuẩn chi phí: tính theo đơn giá Gemini 2.5 Flash ($0.30/1M input · $2.50/1M output). Đóng băng prompt v2 trước khi chạy 30 runs.",
        font_size=11.2, bold=True, color=TEAL_ACCENT, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_slide_number(slide, slide_num)


def build_judge_calibration_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 28: Independent Judge Calibration with 30 Blinded Human Labels (W6-2)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "4.2 Hiệu chỉnh Claude Judge bằng 30 Nhãn tay Mù (W6-2)")

    _add_fitted_picture(
        slide, IMG_W8 / "02_w62_calibration_confusion.png",
        box_left=0.35, box_top=0.92, box_w=9.30, box_h=4.36,
    )

    # 3 crisp bottom takeaway cards
    cards = [
        ("Đồng thuận & Độ phủ", "Raw Agreement 73.33% (22/30) · Cohen's κ = 0.4872 · Recall 91.67% (chỉ 1 FN ranh giới).", HUST_RED, HUST_RED_SOFT),
        ("Phân tích 8 ca bất đồng", "5/8 ca do snippet CSV bị cắt ngắn; 2/8 ca Judge v1 quá lỏng khi gộp nguồn hoặc mở rộng phạm vi.", HUST_GOLD, HUST_GOLD_SOFT),
        ("Hành động hiệu chỉnh", "Siết prompt thành Judge v2 (bắt chặt lỗi gán nhầm [^REF_X]) và chấm lại đồng nhất toàn bộ 45 runs.", TEAL_ACCENT, TEAL_SOFT),
    ]
    cw = 2.98
    gap = 0.18
    for idx, (title, body, accent, fill) in enumerate(cards):
        x = 0.35 + idx * (cw + gap)
        add_rect(
            slide, left=x, top=5.42, width=cw, height=1.32,
            fill=fill, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.07,
        )
        add_rect(slide, left=x, top=5.42, width=0.08, height=1.32, fill=accent)
        add_textbox(
            slide, left=x + 0.16, top=5.50, width=cw - 0.24, height=0.26,
            text=title, font_size=12.0, bold=True, color=HUST_RED_DARK if accent != TEAL_ACCENT else TEAL_ACCENT,
        )
        add_textbox(
            slide, left=x + 0.16, top=5.78, width=cw - 0.24, height=0.90,
            text=body, font_size=11.0, color=INK_DARK, line_spacing=1.16,
        )
    add_slide_number(slide, slide_num)


def build_benchmark_results_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 29: Official 30-Run Benchmark Results across TC01-TC10 (W6-1)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "4.3 Kết quả Benchmark Chính thức: 30 Runs (10 TC × 3 Lượt)")

    _add_fitted_picture(
        slide, IMG_W8 / "01_benchmark_30runs_per_tc.png",
        box_left=0.35, box_top=0.90, box_w=9.30, box_h=4.92,
    )

    add_rect(
        slide, left=0.35, top=5.94, width=9.30, height=0.80,
        fill=HUST_RED_SOFT, border=HUST_RED, border_pt=0.9, rounded=True, corner_radius=0.08,
    )
    add_rect(slide, left=0.35, top=5.94, width=0.09, height=0.80, fill=HUST_RED)
    add_textbox(
        slide, left=0.54, top=6.00, width=9.00, height=0.68,
        text=(
            "Điểm nổi bật (30/30 COMPLETED): Citation Validity 100.0% · Từ chối bịa đặt TC10 đạt 3/3 (100%) · ANL = 2.10 vòng.\n"
            "Hiệu năng vượt xa mục tiêu: Độ trễ TB 138.7s (p95 190.9s < 300s) · 41.5k token (~28% trần) · Chi phí $0.0359/phiên (rẻ ~2.8×)."
        ),
        font_size=11.5, bold=True, color=INK_DARK, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.22,
    )
    add_slide_number(slide, slide_num)


def build_ablation_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 30: Ablation Study proving Reflector, Citation Guard & HITL Architecture (W6-4)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "4.4 Thí nghiệm Ablation — Định lượng Đóng góp 3 Thành phần Lõi")

    # Full-size crisp chart (chart already carries the 3 detailed bottom callouts)
    _add_fitted_picture(
        slide, IMG_W8 / "03_w64_ablation_comparison.png",
        box_left=0.35, box_top=0.90, box_w=9.30, box_h=5.24,
    )

    add_rect(
        slide, left=0.35, top=6.24, width=9.30, height=0.50,
        fill=HUST_RED_SOFT, border=HUST_RED, border_pt=0.85, rounded=True, corner_radius=0.14,
    )
    add_textbox(
        slide, left=0.48, top=6.27, width=9.05, height=0.44,
        text="Kết luận: Cả 3 thành phần đều có giá trị định lượng rõ rệt — Reflector giữ độ phủ, Guard giữ 100% trích dẫn, 3 HITL gần như 0 overhead.",
        font_size=11.4, bold=True, color=HUST_RED_DARK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_slide_number(slide, slide_num)


def build_v1_v2_and_limitations_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 31: Iterative Spiral Tuning (v1 -> v2) & Honest NFR Audit (W6-5 & W6-6)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "4.5 Tinh chỉnh Vòng xoắn ốc (v1 → v2) & Đối chiếu NFR Thực tế")

    _add_fitted_picture(
        slide, IMG_W8 / "04_w65_v1_vs_v2_and_nfr.png",
        box_left=0.35, box_top=0.90, box_w=9.30, box_h=4.34,
    )

    # Bottom honest limitation breakdown (2 side-by-side boxes)
    add_rect(
        slide, left=0.35, top=5.38, width=4.54, height=1.36,
        fill=HUST_RED_SOFT, border=HUST_RED, border_pt=0.85, rounded=True, corner_radius=0.07,
    )
    add_textbox(
        slide, left=0.50, top=5.45, width=4.26, height=0.26,
        text="Nhận diện Giới hạn 1 · Faithfulness (78.91% vs 95%)",
        font_size=11.8, bold=True, color=HUST_RED_DARK,
    )
    add_textbox(
        slide, left=0.50, top=5.73, width=4.26, height=0.94,
        text="Dưới Claude Judge v2 khắt khe, model nhẹ Gemini Flash đôi lúc gộp 2 nguồn chỉ gắn 1 thẻ [^REF_X] hoặc diễn đạt rộng ở câu chuyển đoạn. TC03/04 đạt 87–90%, p95 đạt 94.6%.",
        font_size=10.8, color=INK_DARK, line_spacing=1.16,
    )

    add_rect(
        slide, left=5.11, top=5.38, width=4.54, height=1.36,
        fill=HUST_GOLD_SOFT, border=HUST_GOLD, border_pt=0.85, rounded=True, corner_radius=0.07,
    )
    add_textbox(
        slide, left=5.26, top=5.45, width=4.26, height=0.26,
        text="Nhận diện Giới hạn 2 · SRR tự động (60.85% vs 85%)",
        font_size=11.8, bold=True, color=HUST_RED_DARK,
    )
    add_textbox(
        slide, left=5.26, top=5.73, width=4.26, height=0.94,
        text="Đo ở chế độ tự động (không có người lọc HITL 2) và Scholar Free Pool hay trả 429. Nâng cấp v2 giúp TC07 PDF nhảy +37.5 pp (36.4% → 73.9%); HITL 2 thực tế lọc nhiễu tốt hơn.",
        font_size=10.8, color=INK_DARK, line_spacing=1.16,
    )
    add_slide_number(slide, slide_num)


def build_part(bundle: TemplateBundle, start_slide_num: int = 26) -> int:
    n = start_slide_num
    build_section4_divider(bundle, n); n += 1
    build_eval_protocol_slide(bundle, n); n += 1
    build_judge_calibration_slide(bundle, n); n += 1
    build_benchmark_results_slide(bundle, n); n += 1
    build_ablation_slide(bundle, n); n += 1
    build_v1_v2_and_limitations_slide(bundle, n); n += 1
    return n
