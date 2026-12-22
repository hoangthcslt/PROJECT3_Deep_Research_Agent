"""Part 3: Implementation & Progress v1.0 (Slides 20-25).

Maps Chapter 7 (7-week plan) directly against verified v1.0 deliverables,
including real Web UI screenshots from `report/weekly/images_week5/`.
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
    INK_LIGHT,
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
IMG_W5 = REPO_ROOT / "report" / "weekly" / "images_week5"
IMG_W7 = REPO_ROOT / "report" / "weekly" / "images_week7"


def _add_fitted_picture(
    slide,
    img_path: Path,
    box_left: float,
    box_top: float,
    box_w: float,
    box_h: float,
    *,
    pad: float = 0.05,
    frame_fill: RGBColor = WHITE,
    frame_border: RGBColor | None = BORDER_GRAY,
) -> None:
    if frame_border is not None:
        add_rect(
            slide,
            left=box_left,
            top=box_top,
            width=box_w,
            height=box_h,
            fill=frame_fill,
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


def _style_cell(
    cell,
    text: str,
    *,
    font_size: float = 11.2,
    bold: bool = False,
    color: RGBColor = INK_DARK,
    fill: RGBColor | None = None,
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.08)
    cell.margin_right = Inches(0.08)
    cell.margin_top = Inches(0.04)
    cell.margin_bottom = Inches(0.04)
    if fill is not None:
        cell.fill.solid()
        cell.fill.fore_color.rgb = fill
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = 1.12
    run = p.add_run()
    run.text = text
    run.font.name = FONT_MAIN
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color


def _add_bullets(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    items: list[tuple[str, str]],
    *,
    font_size: float = 11.8,
    space_after: float = 5.5,
) -> None:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.01)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.16
        rb = p.add_run()
        rb.text = "• "
        rb.font.name = FONT_MAIN
        rb.font.size = Pt(font_size)
        rb.font.bold = True
        rb.font.color.rgb = HUST_RED
        r1 = p.add_run()
        r1.text = lead
        r1.font.name = FONT_MAIN
        r1.font.size = Pt(font_size)
        r1.font.bold = True
        r1.font.color.rgb = INK_DARK
        r2 = p.add_run()
        r2.text = body
        r2.font.name = FONT_MAIN
        r2.font.size = Pt(font_size)
        r2.font.color.rgb = INK_MUTED


def build_section3_divider(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 20: Section 03 Divider."""
    slide = add_slide(bundle.prs, LAYOUT_DIVIDER, clear_placeholders=True)

    add_pill_badge(
        slide, left=4.15, top=2.12, width=1.70, height=0.40,
        text="PHẦN 03", fill=HUST_GOLD, text_color=INK_DARK, font_size=13.0,
    )
    add_textbox(
        slide, left=1.30, top=2.70, width=7.40, height=1.55,
        text="Hiện thực hóa & Tiến độ\nTriển khai Bản v1.0",
        font_size=34, bold=True, color=WHITE,
        align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.22,
    )
    add_rect(slide, left=4.20, top=4.42, width=1.60, height=0.05, fill=HUST_GOLD)
    add_textbox(
        slide, left=1.00, top=4.68, width=8.00, height=0.60,
        text="Tiến độ 7 tuần  ·  Chi tiết triển khai Backend/LangGraph  ·  Minh chứng giao diện Web UI",
        font_size=14.2, color=WHITE, align=PP_ALIGN.CENTER,
    )
    add_slide_number(slide, slide_num, color=WHITE)


def build_progress_roadmap_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 21: 7-Week Plan vs Actual v1.0 Delivery."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "3.1 Lộ trình 7 Tuần: Từ Đề xuất Đầu kỳ đến Bản v1.0")

    rows = [
        ("Tuần", "Giai đoạn theo kế hoạch", "Kết quả thực tế đã hoàn thành (Bản v1.0)", "Trạng thái"),
        ("W1–W2", "Phân tích SRS/SAD & Scaffolding", "14 UC PlantUML, Backend FastAPI, Frontend React, Docker 3 CSDL", "Hoàn thành"),
        ("W3", "Đấu nối API thật & 5 Tools lõi", "Scholar (aiolimiter + cache), Tavily, read_url (SSRF), PyMuPDF, Qdrant & Neo4j", "Hoàn thành"),
        ("W4", "LangGraph 10 Node & Guardrails", "7 node xử lý + 3 node HITL độc lập, AsyncPostgresSaver, Citation Guard", "Hoàn thành"),
        ("W5", "WebSocket, UI 3 HITL & Xuất bản", "WS v1 (replay 500 events), 4 màn hình React, xuất .md/.pdf/.bib, upload PDF", "Hoàn thành*"),
        ("W6", "Thực nghiệm Benchmark & Ablation", "30 runs (10 TC × 3), 30 nhãn tay hiệu chỉnh Claude Judge, 15 runs Ablation", "Hoàn thành*"),
        ("W7", "Đóng gói Prod, Bảo mật & Demo", "Docker Prod 5/5 healthy, kiểm toán 10/10 PASS, 3 Golden Runs, tag v1.0", "Hoàn thành"),
    ]

    tbl_shape = slide.shapes.add_table(len(rows), 4, Inches(0.35), Inches(0.92), Inches(9.30), Inches(4.78))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(0.86)
    tbl.columns[1].width = Inches(2.54)
    tbl.columns[2].width = Inches(4.65)
    tbl.columns[3].width = Inches(1.25)

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            if r_idx == 0:
                _style_cell(cell, val, font_size=11.8, bold=True, color=WHITE, fill=HUST_RED)
            else:
                bg = BG_CARD if r_idx % 2 == 1 else WHITE
                if c_idx == 0:
                    _style_cell(cell, val, font_size=11.5, bold=True, color=HUST_RED_DARK, fill=bg, align=PP_ALIGN.CENTER)
                elif c_idx == 3:
                    _style_cell(cell, val, font_size=11.2, bold=True, color=TEAL_ACCENT, fill=TEAL_SOFT, align=PP_ALIGN.CENTER)
                elif c_idx == 1:
                    _style_cell(cell, val, font_size=11.2, bold=True, color=INK_DARK, fill=bg)
                else:
                    _style_cell(cell, val, font_size=11.2, bold=False, color=INK_DARK, fill=bg)

    # Bottom transparent scope note
    add_rect(
        slide, left=0.35, top=5.86, width=9.30, height=0.88,
        fill=HUST_GOLD_SOFT, border=HUST_GOLD, border_pt=0.9, rounded=True, corner_radius=0.08,
    )
    add_rect(slide, left=0.35, top=5.86, width=0.09, height=0.88, fill=HUST_GOLD)
    add_textbox(
        slide, left=0.54, top=5.94, width=9.00, height=0.72,
        text=(
            "*Điều chỉnh phạm vi minh bạch ở mốc v1.0:\n"
            "• W5-6 (Google OAuth2 UI & UC-13): thuộc nhóm mở rộng, tạm hoãn ở v1.0 để ưu tiên độ ổn định lõi & bảo mật.\n"
            "• W6-3 (So sánh lại baseline Đồ án 2): bỏ qua theo thống nhất; thay bằng Ablation Study 3 thành phần lõi."
        ),
        font_size=11.2, color=INK_DARK, line_spacing=1.18,
    )
    add_slide_number(slide, slide_num)


def build_backend_impl_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 22: Deep-Dive into Actual Backend, Tools & Key Upgrades vs Initial Proposal."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "3.2 Chi tiết Hiện thực hóa Backend, Tools & Điều chỉnh v1.0")

    # 3 vertical engineering columns
    cols = [
        (
            "TẦNG TOOLS & CSDL (W3)",
            HUST_RED,
            [
                ("Semantic Scholar: ", "header x-api-key, aiolimiter 1.2s, cache SQLite 7 ngày."),
                ("Tavily + 429 Fallback: ", "tự động dự phòng tìm học thuật khi Scholar giới hạn."),
                ("read_url & parse_pdf: ", "chặn SSRF mọi bước redirect; PyMuPDF giữ bảng đa cột."),
                ("Qdrant & Neo4j: ", "vector 768d lọc session_id; Neo4j MERGE pluggable."),
            ],
        ),
        (
            "LANGGRAPH & API (W4–W5)",
            HUST_GOLD,
            [
                ("10 Nodes tách bạch: ", "3 node HITL không gọi LLM trước interrupt()."),
                ("AsyncPostgresSaver: ", "lưu 6 bảng ORM + checkpoint, tự khôi phục sau restart."),
                ("WebSocket v1: ", "bộ đệm 500 sự kiện & replay ?last_event_id=N."),
                ("Xuất bản 3 định dạng: ", "Markdown, PDF (PyMuPDF Story UTF-8) & BibTeX."),
            ],
        ),
        (
            "ĐIỀU CHỈNH SO VỚI ĐỀ XUẤT",
            TEAL_ACCENT,
            [
                ("Embedding mới: ", "chuyển sang gemini-embedding-001 (768d) do model cũ ngừng."),
                ("Citation Guard nâng cấp: ", "kiểm evidence khớp chunk + 2xx/3xx HEAD/GET + DOI."),
                ("PDF upload ở HITL 1: ", "gắn chắc REF_PDF_X (Tier 1), bỏ qua soft-cap đọc."),
                ("Chống Race Condition: ", "khóa persist_lock đảm bảo lưu DB trước khi mở HITL."),
            ],
        ),
    ]

    cw = 2.98
    gap = 0.18
    for idx, (title, accent, items) in enumerate(cols):
        x = 0.35 + idx * (cw + gap)
        add_rect(
            slide, left=x, top=0.92, width=cw, height=5.82,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=1.0, rounded=True, corner_radius=0.06,
        )
        add_rect(slide, left=x, top=0.92, width=cw, height=0.44, fill=accent)
        add_textbox(
            slide, left=x + 0.10, top=0.95, width=cw - 0.20, height=0.38,
            text=title, font_size=12.2, bold=True, color=WHITE if accent != HUST_GOLD else INK_DARK,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
        )
        _add_bullets(
            slide, left=x + 0.12, top=1.48, width=cw - 0.24, height=5.12,
            items=items, font_size=11.8, space_after=10.5,
        )

    add_slide_number(slide, slide_num)


def build_ui_input_hitl1_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 23: Real Web UI Screenshots — Screen 1 (Research Input) & HITL 1 Modal."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "3.3 Minh chứng Giao diện Thực tế: Khởi tạo & HITL 1")

    # Left: Screen 1 Research Input
    add_rect(slide, left=0.35, top=0.90, width=4.54, height=0.38, fill=HUST_RED, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=0.45, top=0.92, width=4.34, height=0.34,
        text="Màn hình 1 · Cấu hình Đề tài, PDF & URL ưu tiên",
        font_size=12.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide, IMG_W5 / "01_research_input.png",
        box_left=0.35, box_top=1.34, box_w=4.54, box_h=4.32,
        frame_fill=RGBColor(0x0F, 0x17, 0x2A),
    )
    add_rect(
        slide, left=0.35, top=5.74, width=4.54, height=1.00,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.07,
    )
    add_textbox(
        slide, left=0.48, top=5.82, width=4.30, height=0.84,
        text=(
            "• Chọn độ sâu Quick / Standard / Deep & khoảng năm.\n"
            "• Kéo thả PDF nền tảng (kiểm magic bytes %PDF-, ≤ 25 MB) và thêm URL ưu tiên."
        ),
        font_size=11.3, color=INK_DARK, line_spacing=1.20,
    )

    # Right: HITL 1 Plan Approval Modal
    add_rect(slide, left=5.11, top=0.90, width=4.54, height=0.38, fill=HUST_GOLD, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=5.21, top=0.92, width=4.34, height=0.34,
        text="HITL 1 · Phê duyệt & Hiệu chỉnh Kế hoạch",
        font_size=12.0, bold=True, color=INK_DARK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide, IMG_W5 / "02_hitl1_plan_approval.png",
        box_left=5.11, box_top=1.34, box_w=4.54, box_h=4.32,
        frame_fill=RGBColor(0x0F, 0x17, 0x2A),
    )
    add_rect(
        slide, left=5.11, top=5.74, width=4.54, height=1.00,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.07,
    )
    add_textbox(
        slide, left=5.24, top=5.82, width=4.30, height=0.84,
        text=(
            "• Đóng băng state bằng interrupt() tại AsyncPostgresSaver.\n"
            "• Cho phép thêm/sửa/xóa 3–5 câu hỏi phụ & chọn nguồn (Academic / Web) trước khi tìm kiếm."
        ),
        font_size=11.3, color=INK_DARK, line_spacing=1.20,
    )
    add_slide_number(slide, slide_num)


def build_ui_hitl2_hitl3_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 24: Real Web UI Screenshots — HITL 2 (Source Curation) & HITL 3 (Report Review)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "3.4 Minh chứng Giao diện Thực tế: HITL 2 & HITL 3")

    # Left: HITL 2 Source Curation Modal
    add_rect(slide, left=0.35, top=0.90, width=4.54, height=0.38, fill=HUST_RED, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=0.45, top=0.92, width=4.34, height=0.34,
        text="HITL 2 · Tuyển chọn Nguồn theo Hạng Uy tín",
        font_size=12.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide, IMG_W5 / "03_hitl2_source_curation.png",
        box_left=0.35, box_top=1.34, box_w=4.54, box_h=4.32,
        frame_fill=RGBColor(0x0F, 0x17, 0x2A),
    )
    add_rect(
        slide, left=0.35, top=5.74, width=4.54, height=1.00,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.07,
    )
    add_textbox(
        slide, left=0.48, top=5.82, width=4.30, height=0.84,
        text=(
            "• Tự phân hạng Tier 1 (học thuật), Tier 2 (kỹ thuật), Tier 3 kèm năm & số trích dẫn.\n"
            "• Người dùng bỏ nguồn nhiễu trước khi Reader đọc sâu."
        ),
        font_size=11.3, color=INK_DARK, line_spacing=1.20,
    )

    # Right: HITL 3 Report Review Modal
    add_rect(slide, left=5.11, top=0.90, width=4.54, height=0.38, fill=TEAL_ACCENT, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=5.21, top=0.92, width=4.34, height=0.34,
        text="HITL 3 · Duyệt Báo cáo & Phản hồi Viết lại",
        font_size=12.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide, IMG_W5 / "04_hitl3_report_review.png",
        box_left=5.11, box_top=1.34, box_w=4.54, box_h=4.32,
        frame_fill=RGBColor(0x0F, 0x17, 0x2A),
    )
    add_rect(
        slide, left=5.11, top=5.74, width=4.54, height=1.00,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.07,
    )
    add_textbox(
        slide, left=5.24, top=5.82, width=4.30, height=0.84,
        text=(
            "• Xem trước báo cáo đã qua Citation Guardrail.\n"
            "• Phê duyệt xuất bản, hủy phiên hoặc nhập góp ý viết lại (tối đa 2 lượt, kiểm SessionBudget)."
        ),
        font_size=11.3, color=INK_DARK, line_spacing=1.20,
    )
    add_slide_number(slide, slide_num)


def build_ui_report_kg_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 25: Final Report View + Citation Popover + Knowledge Graph & Offline Demo."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "3.5 Sản phẩm Đầu ra: Báo cáo, Đồ thị Tri thức & Demo Offline")

    # Left: Report View + Citation Popover screenshot
    add_rect(slide, left=0.35, top=0.90, width=5.15, height=0.36, fill=HUST_RED, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=0.45, top=0.91, width=4.95, height=0.34,
        text="Báo cáo 5 phần · Popover đối soát [REF_X] · Xuất .md / .pdf / .bib",
        font_size=11.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide, IMG_W5 / "05_report_view_popover.png",
        box_left=0.35, box_top=1.32, box_w=5.15, box_h=5.42,
        frame_fill=RGBColor(0x0F, 0x17, 0x2A),
    )

    # Right top: Knowledge Graph screenshot
    add_rect(slide, left=5.68, top=0.90, width=3.97, height=0.36, fill=TEAL_ACCENT, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=5.78, top=0.91, width=3.77, height=0.34,
        text="Khám phá Đồ thị Tri thức (Neo4j)",
        font_size=11.8, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide, IMG_W5 / "06_knowledge_graph.png",
        box_left=5.68, box_top=1.32, box_w=3.97, box_h=2.55,
        frame_fill=RGBColor(0x0F, 0x17, 0x2A),
    )

    # Right bottom: Deliverables & Golden Offline Demo card
    add_rect(
        slide, left=5.68, top=4.02, width=3.97, height=2.72,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=1.0, rounded=True, corner_radius=0.07,
    )
    add_rect(slide, left=5.68, top=4.02, width=0.09, height=2.72, fill=HUST_GOLD)
    add_textbox(
        slide, left=5.86, top=4.12, width=3.68, height=0.30,
        text="Giá trị Sản phẩm & Chế độ Demo",
        font_size=13.2, bold=True, color=HUST_RED_DARK,
    )
    _add_bullets(
        slide, left=5.86, top=4.48, width=3.68, height=2.16,
        items=[
            ("Đối soát 1 chạm: ", "bấm [REF_X] mở Popover hiện tác giả, năm, DOI & link gốc."),
            ("Xuất bản tức thì: ", "tải .md, .pdf in ấn và references.bib cho Overleaf."),
            ("Demo Offline an toàn: ", "3 Golden Runs (TC01/02/10) phát lại toàn bộ 3 HITL không cần mạng."),
        ],
        font_size=11.6, space_after=7.5,
    )
    add_slide_number(slide, slide_num)


def build_part(bundle: TemplateBundle, start_slide_num: int = 20) -> int:
    n = start_slide_num
    build_section3_divider(bundle, n); n += 1
    build_progress_roadmap_slide(bundle, n); n += 1
    build_backend_impl_slide(bundle, n); n += 1
    build_ui_input_hitl1_slide(bundle, n); n += 1
    build_ui_hitl2_hitl3_slide(bundle, n); n += 1
    build_ui_report_kg_slide(bundle, n); n += 1
    return n
