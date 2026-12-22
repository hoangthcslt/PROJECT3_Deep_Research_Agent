"""Part 2a: System Analysis (Slides 9-13) — Use Case Overview, Domain Model, State Machine & Overall Activity.

Uses high-resolution PlantUML diagrams directly from `figures/`.
Follows concise, high-readability typography established in Slides 1-8.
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
FIGURES_DIR = REPO_ROOT / "figures"


def _add_fitted_picture(
    slide,
    img_path: Path,
    box_left: float,
    box_top: float,
    box_w: float,
    box_h: float,
    *,
    pad: float = 0.06,
    frame_border: RGBColor | None = BORDER_GRAY,
) -> None:
    """Place an image centered and aspect-ratio-fitted inside a clean white frame."""
    if frame_border is not None:
        add_rect(
            slide,
            left=box_left,
            top=box_top,
            width=box_w,
            height=box_h,
            fill=WHITE,
            border=frame_border,
            border_pt=0.9,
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


def _add_info_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    title: str,
    body: str,
    *,
    accent: RGBColor = HUST_RED,
    fill: RGBColor = BG_CARD,
    title_size: float = 13.5,
    body_size: float = 12.2,
) -> None:
    """Clean left-accented card for concise diagram commentary."""
    add_rect(
        slide,
        left=left,
        top=top,
        width=width,
        height=height,
        fill=fill,
        border=BORDER_GRAY,
        border_pt=0.9,
        rounded=True,
        corner_radius=0.07,
    )
    add_rect(slide, left=left, top=top, width=0.09, height=height, fill=accent)
    add_textbox(
        slide,
        left=left + 0.18,
        top=top + 0.09,
        width=width - 0.28,
        height=0.30,
        text=title,
        font_size=title_size,
        bold=True,
        color=HUST_RED_DARK if accent != TEAL_ACCENT else TEAL_ACCENT,
    )
    add_textbox(
        slide,
        left=left + 0.18,
        top=top + 0.40,
        width=width - 0.28,
        height=height - 0.46,
        text=body,
        font_size=body_size,
        color=INK_DARK,
        line_spacing=1.18,
    )


def build_section2_divider(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 9: Section 02 Divider using HUST Layout 1."""
    slide = add_slide(bundle.prs, LAYOUT_DIVIDER, clear_placeholders=True)

    add_pill_badge(
        slide,
        left=4.15,
        top=2.12,
        width=1.70,
        height=0.40,
        text="PHẦN 02",
        fill=HUST_GOLD,
        text_color=INK_DARK,
        font_size=13.0,
        bold=True,
    )
    add_textbox(
        slide,
        left=1.40,
        top=2.70,
        width=7.20,
        height=1.55,
        text="Phân tích & Thiết kế\nKiến trúc Hệ thống",
        font_size=34,
        bold=True,
        color=WHITE,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
        line_spacing=1.22,
    )
    add_rect(slide, left=4.20, top=4.42, width=1.60, height=0.05, fill=HUST_GOLD)
    add_textbox(
        slide,
        left=1.10,
        top=4.68,
        width=7.80,
        height=0.60,
        text="Mô hình UML (14 UC)  ·  Kiến trúc LangGraph  ·  Lưu trữ đa tầng  ·  Guardrails",
        font_size=14.5,
        color=WHITE,
        align=PP_ALIGN.CENTER,
    )
    add_slide_number(slide, slide_num, color=WHITE)


def build_usecase_overview_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 10: General Use Case Diagrams (Core MVP UC-01..08 + Extended/HITL UC-09..14)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "2.1 Mô hình Ca sử dụng Tổng quát (14 Use Cases)")

    # Left panel: Core MVP (UC-01..UC-08)
    add_rect(slide, left=0.35, top=0.90, width=4.54, height=0.38, fill=HUST_RED, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=0.45, top=0.92, width=4.34, height=0.34,
        text="Nhóm Core MVP (UC-01 – UC-08)",
        font_size=13.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide,
        FIGURES_DIR / "00a_overview_core.png",
        box_left=0.35,
        box_top=1.34,
        box_w=4.54,
        box_h=4.84,
    )

    # Right panel: Extended Scope & HITL (UC-09..UC-14)
    add_rect(slide, left=5.11, top=0.90, width=4.54, height=0.38, fill=HUST_GOLD, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=5.21, top=0.92, width=4.34, height=0.34,
        text="Nhóm Mở rộng & HITL (UC-09 – UC-14)",
        font_size=13.0, bold=True, color=INK_DARK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide,
        FIGURES_DIR / "00b_overview_ext.png",
        box_left=5.11,
        box_top=1.34,
        box_w=4.54,
        box_h=4.84,
    )

    # Bottom takeaway strip (clean single line)
    add_rect(
        slide, left=0.35, top=6.28, width=9.30, height=0.46,
        fill=HUST_RED_SOFT, border=BORDER_GRAY, border_pt=0.8, rounded=True, corner_radius=0.14,
    )
    add_textbox(
        slide, left=0.45, top=6.31, width=9.10, height=0.40,
        text="14 UC đặc tả bằng PlantUML · Bổ sung UC-12 (HITL 2), UC-13 (Sở thích) & UC-14 (HITL 3 review báo cáo).",
        font_size=12.0, bold=True, color=HUST_RED_DARK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_slide_number(slide, slide_num)


def build_domain_bce_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 11: Domain Model (left) + Core Entity Groups & BCE Mapping (right)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "2.2 Mô hình Miền (Domain Model) & Phân lớp BCE")

    # Left: Domain Model UML diagram
    _add_fitted_picture(
        slide,
        FIGURES_DIR / "01_domain.png",
        box_left=0.35,
        box_top=0.92,
        box_w=4.55,
        box_h=5.82,
    )

    # Right: 4 concise entity groups + compact BCE summary
    cards = [
        (
            "Phiên & Kế hoạch",
            "ResearchSession quản lý trạng thái, vòng lặp, số lần viết lại & token; gắn 1 ResearchPlan (3–5 SubQuestion).",
            HUST_RED,
            BG_CARD,
        ),
        (
            "Nguồn, Chunk & Phát hiện",
            "Source phân hạng Tier 1–3 (duyệt ở HITL 2) → Chunk vector (Qdrant) → Finding dạng <Claim, Evidence, Source_ID>.",
            HUST_GOLD,
            BG_CARD,
        ),
        (
            "Báo cáo, Trích dẫn & Đồ thị",
            "Report 5 phần + Citation ([^REF_X], kiểm HTTP/DOI); Author & Concept liên kết trên Neo4j (AUTHORED, CITES, SUPPORTS).",
            TEAL_ACCENT,
            BG_CARD,
        ),
    ]
    y = 0.92
    for title, body, accent, fill in cards:
        _add_info_card(slide, left=5.10, top=y, width=4.55, height=1.34, title=title, body=body, accent=accent, fill=fill)
        y += 1.44

    # Compact BCE Architecture summary card at bottom right
    add_rect(
        slide, left=5.10, top=5.26, width=4.55, height=1.48,
        fill=HUST_RED_SOFT, border=HUST_RED, border_pt=0.9, rounded=True, corner_radius=0.07,
    )
    add_textbox(
        slide, left=5.26, top=5.34, width=4.25, height=0.28,
        text="Phân lớp Boundary – Control – Entity (14 UC)",
        font_size=13.0, bold=True, color=HUST_RED_DARK,
    )
    tb = slide.shapes.add_textbox(Inches(5.26), Inches(5.64), Inches(4.25), Inches(1.04))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.01)
    bce_rows = [
        ("Boundary: ", "4 màn hình React & 3 Modal HITL"),
        ("Control: ", "FastAPI, 7 Node LangGraph, Guardrails"),
        ("Entity: ", "PostgreSQL, Qdrant, Neo4j"),
    ]
    for i, (k, v) in enumerate(bce_rows):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(5.0)
        r1 = p.add_run()
        r1.text = "• " + k
        r1.font.name = FONT_MAIN
        r1.font.size = Pt(12.2)
        r1.font.bold = True
        r1.font.color.rgb = HUST_RED_DARK
        r2 = p.add_run()
        r2.text = v
        r2.font.name = FONT_MAIN
        r2.font.size = Pt(12.2)
        r2.font.color.rgb = INK_DARK

    add_slide_number(slide, slide_num)


def build_state_machine_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 12: ResearchSession State Machine (left) + 4 key lifecycle mechanisms (right)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "2.3 Mô hình Trạng thái Phiên (ResearchSession)")

    # Left: tall vertical state diagram
    _add_fitted_picture(
        slide,
        FIGURES_DIR / "02_state.png",
        box_left=0.35,
        box_top=0.92,
        box_w=3.55,
        box_h=5.82,
    )

    # Right: 4 high-impact blocks
    blocks = [
        (
            "1. Trục 13 trạng thái đồng bộ thời gian thực",
            "Mỗi chuyển trạng thái phát 1 sự kiện WebSocket (UC-04) giúp người dùng theo dõi trực tiếp từng bước suy luận của Agent.",
            HUST_RED,
            BG_CARD,
        ),
        (
            "2. 3 điểm dừng HITL gắn Checkpoint PostgreSQL",
            "WAITING_PLAN_APPROVAL (HITL 1), WAITING_SOURCE_CURATION (HITL 2) và WAITING_REPORT_APPROVAL (HITL 3) đóng băng state — reload hay tắt trình duyệt vẫn tiếp tục được.",
            HUST_RED,
            HUST_RED_SOFT,
        ),
        (
            "3. Hai vòng lặp có kiểm soát ngân sách",
            "Quay lại SEARCHING khi Reflector chấm Coverage < 0.75 (≤ 3 vòng); quay lại SYNTHESIZING khi góp ý viết lại (≤ 2 lần).",
            HUST_GOLD,
            HUST_GOLD_SOFT,
        ),
        (
            "4. Ba trạng thái kết thúc an toàn",
            "COMPLETED (báo cáo đã duyệt) · CANCELLED (người dùng hủy) · FAILED (chạm trần ngân sách hoặc lỗi nghiêm trọng).",
            TEAL_ACCENT,
            TEAL_SOFT,
        ),
    ]
    y = 0.92
    heights = [1.28, 1.54, 1.38, 1.24]
    for (title, body, accent, fill), h in zip(blocks, heights):
        _add_info_card(
            slide, left=4.12, top=y, width=5.53, height=h,
            title=title, body=body, accent=accent, fill=fill,
            title_size=13.5, body_size=12.4,
        )
        y += h + 0.125

    add_slide_number(slide, slide_num)


def build_overall_activity_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 13: Overall Activity Diagram (left) + 4-stage pipeline flow summary (right)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "2.4 Sơ đồ Hoạt động Tổng thể Quy trình Nghiên cứu")

    # Left: overall activity diagram
    _add_fitted_picture(
        slide,
        FIGURES_DIR / "03_activity_overall.png",
        box_left=0.35,
        box_top=0.92,
        box_w=4.05,
        box_h=5.82,
    )

    # Right: 4 end-to-end operational stages
    stages = [
        (
            "Giai đoạn 1 · Khởi tạo & Lập kế hoạch",
            "Nhận đề tài, PDF nền tảng & URL ưu tiên → Planner sinh 3–5 câu hỏi phụ → Dừng HITL 1 để người dùng sửa/duyệt.",
            HUST_RED,
            BG_CARD,
        ),
        (
            "Giai đoạn 2 · Tìm kiếm & Tuyển chọn nguồn",
            "Tìm đa nguồn (Semantic Scholar + Tavily), phân hạng uy tín Tier 1–3 → Dừng HITL 2 để chọn nguồn đáng tin cậy.",
            HUST_GOLD,
            BG_CARD,
        ),
        (
            "Giai đoạn 3 · Đọc sâu, Trích xuất & Phản tư",
            "Đọc PDF/Web vào Qdrant → rút Claim/Evidence & dựng đồ thị Neo4j → Reflector chấm độ phủ, tự lặp nếu Coverage < 0.75.",
            HUST_GOLD,
            HUST_GOLD_SOFT,
        ),
        (
            "Giai đoạn 4 · Tổng hợp, Kiểm định & Xuất bản",
            "Synthesizer viết 5 phần → Citation Guardrail kiểm 100% trích dẫn → Dừng HITL 3 duyệt/viết lại → xuất .md, .pdf, .bib.",
            TEAL_ACCENT,
            TEAL_SOFT,
        ),
    ]
    y = 0.92
    for title, body, accent, fill in stages:
        _add_info_card(
            slide, left=4.60, top=y, width=5.05, height=1.35,
            title=title, body=body, accent=accent, fill=fill,
            title_size=13.5, body_size=12.4,
        )
        y += 1.49

    add_slide_number(slide, slide_num)


def build_part(bundle: TemplateBundle, start_slide_num: int = 9) -> int:
    """Build all 5 slides of Part 2a (System Analysis) and return next slide number."""
    n = start_slide_num
    build_section2_divider(bundle, n); n += 1
    build_usecase_overview_slide(bundle, n); n += 1
    build_domain_bce_slide(bundle, n); n += 1
    build_state_machine_slide(bundle, n); n += 1
    build_overall_activity_slide(bundle, n); n += 1
    return n
