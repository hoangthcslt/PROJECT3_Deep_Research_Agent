"""Build the Final Defense v1.1 presentation (14 main slides + 3 backup slides).

Preserves the user's hand-edited Cover Slide from MOWSIS_Project3_v1_0.pptx
and outputs to Slide/Report_15_12_2026/MOWSIS_Project3_Final_v1_1.pptx without
overwriting the v1.0 deck.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

BUILDER_DIR = Path(__file__).resolve().parent
if str(BUILDER_DIR) not in sys.path:
    sys.path.insert(0, str(BUILDER_DIR))

from theme import (  # noqa: E402
    BG_CARD,
    BORDER_GRAY,
    FONT_MAIN,
    FONT_MONO,
    HUST_GOLD,
    HUST_GOLD_SOFT,
    HUST_RED,
    HUST_RED_DARK,
    HUST_RED_SOFT,
    INK_DARK,
    INK_LIGHT,
    INK_MUTED,
    LAYOUT_CONTENT,
    LAYOUT_CONTENT_MIN,
    LAYOUT_SIDEBAR_RED,
    LAYOUT_THANKYOU,
    SLIDE_ROOT,
    TEAL_ACCENT,
    TEAL_SOFT,
    WHITE,
    add_header_title,
    add_pill_badge,
    add_rect,
    add_slide,
    add_slide_number,
    add_textbox,
)

REPO_ROOT = SLIDE_ROOT.parent.parent
V1_DECK_PATH = SLIDE_ROOT / "MOWSIS_Project3_v1_0.pptx"
FINAL_OUTPUT_PATH = SLIDE_ROOT / "MOWSIS_Project3_Final_v1_1.pptx"

IMG_W8 = REPO_ROOT / "report" / "weekly" / "images_week8"
IMG_UI = REPO_ROOT / "docs" / "ui-review" / "phase-4" / "after" / "w1440"
IMG_FIG = REPO_ROOT / "figures"

# Soft neutral / warning accents aligned with HUST palette
AMBER_BORDER = RGBColor(0xD9, 0x77, 0x06)
SLATE_SOFT = RGBColor(0xF1, 0xF5, 0xF9)


# ---------------------------------------------------------------------------
# Reusable helpers
# ---------------------------------------------------------------------------
def _add_fitted_picture(
    slide,
    img_path: Path,
    box_left: float,
    box_top: float,
    box_w: float,
    box_h: float,
    *,
    pad: float = 0.04,
    frame_fill: RGBColor = WHITE,
    frame_border: RGBColor | None = BORDER_GRAY,
    border_pt: float = 0.9,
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
            border_pt=border_pt,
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
    slide.shapes.add_picture(
        str(img_path), Inches(left), Inches(top), width=Inches(draw_w), height=Inches(draw_h)
    )


def _add_bullets(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    items: list[tuple[str, str]],
    *,
    font_size: float = 13.0,
    space_after: float = 7.0,
    line_spacing: float = 1.18,
    bullet_color: RGBColor = HUST_RED,
    body_color: RGBColor = INK_MUTED,
) -> None:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.01)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = line_spacing

        rb = p.add_run()
        rb.text = "• "
        rb.font.name = FONT_MAIN
        rb.font.size = Pt(font_size)
        rb.font.bold = True
        rb.font.color.rgb = bullet_color

        if lead:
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
        r2.font.color.rgb = body_color


def _style_cell(
    cell,
    text: str,
    *,
    font_size: float = 11.8,
    bold: bool = False,
    color: RGBColor = INK_DARK,
    fill: RGBColor | None = None,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    line_spacing: float = 1.12,
    pad_x: float = 0.08,
    pad_y: float = 0.04,
) -> None:
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(pad_x)
    cell.margin_right = Inches(pad_x)
    cell.margin_top = Inches(pad_y)
    cell.margin_bottom = Inches(pad_y)
    if fill is not None:
        cell.fill.solid()
        cell.fill.fore_color.rgb = fill
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.name = FONT_MAIN
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color


def _add_takeaway_strip(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    lead: str,
    body: str,
    *,
    accent: RGBColor = HUST_RED,
    fill: RGBColor = HUST_RED_SOFT,
    font_size: float = 12.6,
) -> None:
    add_rect(
        slide,
        left=left,
        top=top,
        width=width,
        height=height,
        fill=fill,
        border=BORDER_GRAY,
        border_pt=0.85,
        rounded=True,
        corner_radius=0.08,
    )
    add_rect(slide, left=left, top=top, width=0.09, height=height, fill=accent)
    tb = slide.shapes.add_textbox(
        Inches(left + 0.20), Inches(top + 0.04), Inches(width - 0.30), Inches(height - 0.08)
    )
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.01)
    p = tf.paragraphs[0]
    p.line_spacing = 1.15
    r1 = p.add_run()
    r1.text = lead
    r1.font.name = FONT_MAIN
    r1.font.size = Pt(font_size)
    r1.font.bold = True
    r1.font.color.rgb = accent if accent != HUST_GOLD else HUST_RED_DARK
    r2 = p.add_run()
    r2.text = body
    r2.font.name = FONT_MAIN
    r2.font.size = Pt(font_size)
    r2.font.color.rgb = INK_DARK


def _add_arrow_right(slide, left: float, top: float, width: float = 0.22, height: float = 0.22, fill: RGBColor = HUST_RED) -> None:
    sh = slide.shapes.add_shape(
        MSO_SHAPE.RIGHT_ARROW, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    sh.line.fill.background()


def _add_arrow_down(slide, left: float, top: float, width: float = 0.24, height: float = 0.22, fill: RGBColor = HUST_RED) -> None:
    sh = slide.shapes.add_shape(
        MSO_SHAPE.DOWN_ARROW, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    sh.line.fill.background()


def _add_backup_header(slide, title: str, badge_label: str) -> None:
    add_textbox(
        slide,
        left=0.32,
        top=0.10,
        width=7.75,
        height=0.46,
        text=title,
        font_size=18.5,
        bold=True,
        color=WHITE,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_pill_badge(
        slide,
        left=8.22,
        top=0.16,
        width=1.45,
        height=0.34,
        text=badge_label,
        fill=HUST_GOLD,
        text_color=INK_DARK,
        font_size=10.5,
        bold=True,
    )


# ---------------------------------------------------------------------------
# Slide 1: Clone & lightly update user's hand-edited Cover Slide from v1.0
# ---------------------------------------------------------------------------
def load_cover_from_v1() -> Presentation:
    """Load MOWSIS_Project3_v1_0.pptx, keep ONLY Slide 1, and update version badge."""
    prs = Presentation(str(V1_DECK_PATH))
    sld_id_lst = prs.slides._sldIdLst  # noqa: SLF001
    for sld_id in list(sld_id_lst)[1:]:
        r_id = sld_id.rId
        prs.part.drop_rel(r_id)
        sld_id_lst.remove(sld_id)

    cover = prs.slides[0]
    for sh in cover.shapes:
        if sh.name == "Rounded Rectangle 6" and sh.has_text_frame:
            sh.width = Inches(2.72)
            for p in sh.text_frame.paragraphs:
                if p.runs:
                    p.runs[0].text = "BÁO CÁO CUỐI KỲ · v1.1"
                    for extra in p.runs[1:]:
                        extra.text = ""
                else:
                    p.text = "BÁO CÁO CUỐI KỲ · v1.1"
        elif sh.name == "Rounded Rectangle 7":
            sh.width = Inches(2.72)

    return prs


# ---------------------------------------------------------------------------
# Slide 2: Mục lục 4 phần (LAYOUT_SIDEBAR_RED)
# ---------------------------------------------------------------------------
def build_slide_02_agenda(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_SIDEBAR_RED, clear_placeholders=True)

    add_textbox(
        slide,
        left=3.84,
        top=0.32,
        width=5.80,
        height=0.28,
        text="BÁO CÁO CUỐI KỲ  ·  PHIÊN BẢN v1.1  (14 SLIDES CHÍNH + 3 BACKUP)",
        font_size=10.2,
        bold=True,
        color=HUST_RED,
    )
    add_textbox(
        slide,
        left=3.84,
        top=0.60,
        width=5.80,
        height=0.52,
        text="NỘI DUNG TRÌNH BÀY",
        font_size=24,
        bold=True,
        color=INK_DARK,
    )
    add_rect(slide, left=3.84, top=1.16, width=1.60, height=0.055, fill=HUST_RED)
    add_rect(slide, left=5.50, top=1.16, width=0.70, height=0.055, fill=HUST_GOLD)

    sections = [
        (
            "01",
            "Bài toán & Kiến trúc Lõi",
            "Khảo sát tài liệu CNTT theo nguyên tắc No Citation, No Claim; LangGraph 10 Node (3 chốt HITL) & 3 tầng CSDL.",
            "Slide 3–4",
            HUST_RED,
            HUST_RED_SOFT,
            HUST_RED_DARK,
        ),
        (
            "02",
            "Đột phá Nâng cấp v1.0 → v1.1",
            "Chunking cấu trúc ($0 API), Guardrail 2 tầng & HITL 1 mới, Surgical Edit/Song ngữ ENG–VIE & Giao diện Light Academic.",
            "Slide 5–9",
            HUST_RED_DARK,
            HUST_RED_SOFT,
            HUST_RED_DARK,
        ),
        (
            "03",
            "Kết quả Thực nghiệm & Ablation",
            "Benchmark 30 runs (đạt & vượt 6/8 NFR), đối chiếu trung thực 2 giới hạn và Ablation chứng minh 3 thành phần lõi.",
            "Slide 10–11",
            HUST_GOLD,
            HUST_GOLD_SOFT,
            HUST_RED_DARK,
        ),
        (
            "04",
            "Kiểm chứng, Vận hành & Tổng kết",
            "CI 166 unit + 5 E2E, Bảo mật 10/10, Docker Prod 5/5 healthy, Đóng góp chính, Hạn chế & Hướng phát triển.",
            "Slide 12–14",
            TEAL_ACCENT,
            TEAL_SOFT,
            TEAL_ACCENT,
        ),
    ]

    start_y = 1.46
    card_h = 1.18
    gap = 0.18

    for idx, (num, title, desc, slides_lbl, num_fill, tag_fill, tag_color) in enumerate(sections):
        y = start_y + idx * (card_h + gap)
        add_rect(
            slide,
            left=3.84,
            top=y,
            width=5.82,
            height=card_h,
            fill=BG_CARD,
            border=BORDER_GRAY,
            border_pt=0.95,
            rounded=True,
            corner_radius=0.08,
        )
        num_box = add_rect(
            slide,
            left=3.98,
            top=y + 0.18,
            width=0.66,
            height=0.82,
            fill=num_fill,
            border=None,
            rounded=True,
            corner_radius=0.16,
        )
        ntf = num_box.text_frame
        ntf.vertical_anchor = MSO_ANCHOR.MIDDLE
        np = ntf.paragraphs[0]
        np.alignment = PP_ALIGN.CENTER
        nr = np.add_run()
        nr.text = num
        nr.font.name = FONT_MAIN
        nr.font.size = Pt(18)
        nr.font.bold = True
        nr.font.color.rgb = WHITE if num_fill != HUST_GOLD else INK_DARK

        add_pill_badge(
            slide,
            left=8.52,
            top=y + 0.16,
            width=1.02,
            height=0.28,
            text=slides_lbl,
            fill=tag_fill,
            text_color=tag_color,
            font_size=9.5,
            bold=True,
        )
        add_textbox(
            slide,
            left=4.78,
            top=y + 0.14,
            width=3.68,
            height=0.34,
            text=title,
            font_size=15.0,
            bold=True,
            color=INK_DARK,
        )
        add_textbox(
            slide,
            left=4.78,
            top=y + 0.50,
            width=4.74,
            height=0.62,
            text=desc,
            font_size=12.0,
            color=INK_MUTED,
            line_spacing=1.18,
        )

    add_textbox(
        slide,
        left=3.84,
        top=7.02,
        width=5.10,
        height=0.34,
        text="Thời lượng trình bày dự kiến: ~10–12 phút  ·  Kèm 3 Backup Slides phục vụ Q&A",
        font_size=9.5,
        italic=True,
        color=INK_LIGHT,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_slide_number(slide, 2, color=HUST_RED)


# ---------------------------------------------------------------------------
# Slide 3: Bài toán & Mục tiêu (1 slide gọn)
# ---------------------------------------------------------------------------
def build_slide_03_problem_goals(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "1. Bài toán & Mục tiêu của MOWSIS")

    _add_takeaway_strip(
        slide,
        left=0.35,
        top=0.88,
        width=9.30,
        height=0.68,
        lead="Mục tiêu cốt lõi: ",
        body="Xây dựng AI Agent khảo sát tài liệu khoa học CNTT tự chủ, kiểm chứng 100% trích dẫn (No Citation, No Claim) và đặt người dùng vào 3 chốt kiểm soát.",
        accent=HUST_RED,
        fill=HUST_RED_SOFT,
        font_size=13.0,
    )

    # LEFT CARD: 3 Pain Points
    add_rect(slide, left=0.35, top=1.74, width=4.48, height=0.44, fill=HUST_RED_DARK, rounded=True, corner_radius=0.12)
    add_textbox(
        slide,
        left=0.48,
        top=1.77,
        width=4.22,
        height=0.38,
        text="3 Điểm nghẽn của LLM Khảo sát Hiện nay",
        font_size=13.5,
        bold=True,
        color=WHITE,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(
        slide,
        left=0.35,
        top=2.26,
        width=4.48,
        height=4.44,
        fill=BG_CARD,
        border=BORDER_GRAY,
        border_pt=0.95,
        rounded=True,
        corner_radius=0.06,
    )
    _add_bullets(
        slide,
        left=0.54,
        top=2.44,
        width=4.12,
        height=4.10,
        items=[
            (
                "Ảo giác nguồn & DOI: ",
                "LLM hay bịa bài báo, gắn nhầm mã trích dẫn hoặc trích từ nguồn đã chết, không thể kiểm chứng học thuật.",
            ),
            (
                "Quy trình hộp đen (Black-box): ",
                "Chạy một mạch từ câu hỏi ra báo cáo; người nghiên cứu không được duyệt kế hoạch, lọc nguồn hay sửa cục bộ.",
            ),
            (
                "Đọc PDF khoa học kém hiệu quả: ",
                "Cắt đoạn theo độ dài cố định làm gãy bảng số liệu và bỏ sót phần Kết quả / Thảo luận ở cuối bài báo.",
            ),
        ],
        font_size=13.2,
        space_after=12.0,
        line_spacing=1.22,
        bullet_color=HUST_RED,
    )

    # RIGHT CARD: 4 Pillars of MOWSIS
    add_rect(slide, left=5.07, top=1.74, width=4.58, height=0.44, fill=TEAL_ACCENT, rounded=True, corner_radius=0.12)
    add_textbox(
        slide,
        left=5.20,
        top=1.77,
        width=4.32,
        height=0.38,
        text="4 Trụ cột Giải pháp trong MOWSIS",
        font_size=13.5,
        bold=True,
        color=WHITE,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(
        slide,
        left=5.07,
        top=2.26,
        width=4.58,
        height=4.44,
        fill=TEAL_SOFT,
        border=BORDER_GRAY,
        border_pt=0.95,
        rounded=True,
        corner_radius=0.06,
    )
    _add_bullets(
        slide,
        left=5.26,
        top=2.42,
        width=4.22,
        height=4.14,
        items=[
            (
                "No Citation, No Claim: ",
                "Mọi luận điểm bắt buộc gắn [^REF_X] và đi qua Citation Guardrail hậu kiểm URL & nguồn đã đọc.",
            ),
            (
                "3 chốt HITL tách node độc lập: ",
                "Duyệt kế hoạch → Chọn nguồn → Duyệt/sửa báo cáo; khôi phục bền vững từ checkpoint khi F5.",
            ),
            (
                "Đa nguồn & Đa tầng tri thức: ",
                "Kết hợp Semantic Scholar, Tavily & PDF tải lên; lưu trữ đồng bộ trên PostgreSQL, Qdrant và Neo4j.",
            ),
            (
                "Kiểm soát ngân sách & phản tư: ",
                "Vòng phản tư Reflector (≤ 3 vòng, ngưỡng Coverage 0.75) và trần SessionBudget 150k token/phiên.",
            ),
        ],
        font_size=12.8,
        space_after=9.0,
        line_spacing=1.18,
        bullet_color=TEAL_ACCENT,
    )

    add_slide_number(slide, 3)


# ---------------------------------------------------------------------------
# Slide 4: Kiến trúc Tổng thể LangGraph 10 Node + 3 CSDL
# ---------------------------------------------------------------------------
def build_slide_04_architecture(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT_MIN, clear_placeholders=True)
    add_header_title(slide, "2. Kiến trúc Tổng thể: LangGraph 10 Node & 3 Tầng CSDL")

    # Panel 1: 10-Node LangGraph Pipeline (Crisp Vector Diagram)
    add_rect(
        slide,
        left=0.35,
        top=0.86,
        width=9.30,
        height=3.48,
        fill=BG_CARD,
        border=BORDER_GRAY,
        border_pt=0.95,
        rounded=True,
        corner_radius=0.05,
    )
    add_textbox(
        slide,
        left=0.52,
        top=0.95,
        width=6.32,
        height=0.28,
        text="Đồ thị LangGraph 10 Node (3 chốt interrupt() tách biệt · 0 gọi lặp LLM)",
        font_size=11.5,
        bold=True,
        color=HUST_RED_DARK,
    )
    # Legend pills top-right inside diagram box
    add_pill_badge(
        slide, left=6.92, top=0.95, width=1.18, height=0.26,
        text="Node xử lý", fill=HUST_RED, text_color=WHITE, font_size=9.2,
    )
    add_pill_badge(
        slide, left=8.18, top=0.95, width=1.32, height=0.26,
        text="Chốt HITL (3)", fill=HUST_GOLD, text_color=INK_DARK, font_size=9.2,
    )

    def _draw_node(left: float, top: float, w: float, h: float, title: str, sub: str, *, is_hitl: bool = False, accent: RGBColor | None = None) -> None:
        fill = HUST_GOLD_SOFT if is_hitl else WHITE
        border = HUST_GOLD if is_hitl else (accent or HUST_RED)
        add_rect(
            slide, left=left, top=top, width=w, height=h,
            fill=fill, border=border, border_pt=1.5 if is_hitl else 1.25,
            rounded=True, corner_radius=0.14,
        )
        add_textbox(
            slide, left=left + 0.05, top=top + 0.07, width=w - 0.10, height=0.28,
            text=title, font_size=11.2, bold=True,
            color=HUST_RED_DARK if is_hitl else (accent or HUST_RED_DARK),
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
        )
        add_textbox(
            slide, left=left + 0.05, top=top + 0.35, width=w - 0.10, height=h - 0.40,
            text=sub, font_size=9.8, color=INK_MUTED,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.TOP, line_spacing=1.08,
        )

    # Row A (Nodes 1 -> 5): left to right
    nw, nh = 1.56, 0.88
    gap = 0.28
    row1_y = 1.38
    row1 = [
        ("1. Planner", "Guardrail 2 tầng\n& Lập câu hỏi phụ", False, HUST_RED),
        ("2. HITL 1", "Duyệt / Sửa /\nReplan kế hoạch", True, None),
        ("3. Searcher", "Scholar + Tavily\n+ PDF tải lên", False, HUST_RED),
        ("4. HITL 2", "Lọc & chọn nguồn\nđể đọc sâu", True, None),
        ("5. Reader", "Chunk cấu trúc\n& nhúng Qdrant", False, TEAL_ACCENT),
    ]
    for i, (t, s, is_h, acc) in enumerate(row1):
        x = 0.54 + i * (nw + gap)
        _draw_node(x, row1_y, nw, nh, t, s, is_hitl=is_h, accent=acc)
        if i < len(row1) - 1:
            _add_arrow_right(slide, x + nw + 0.05, row1_y + 0.34, width=0.18, height=0.20, fill=HUST_RED)

    # Down arrow on the right connecting Node 5 (Reader) -> Node 6 (Extractor)
    _add_arrow_down(slide, left=0.54 + 4 * (nw + gap) + nw / 2 - 0.11, top=2.32, width=0.22, height=0.24, fill=TEAL_ACCENT)

    # Row B (Nodes 10 <- 6): right to left (snake flow) so arrows stay super clean!
    row2_y = 2.62
    row2 = [
        ("10. HITL 3", "Surgical Edit,\nRollback & Re-Search", True, None),
        ("9. Synthesizer", "Tổng hợp báo cáo\n+ Citation Guard", False, HUST_RED),
        ("8. Reflector", "Chấm Coverage\n(< 0.75 → lặp)", False, HUST_RED_DARK),
        ("7. KG Builder", "Ghi MERGE Neo4j\ntheo session_id", False, TEAL_ACCENT),
        ("6. Extractor", "Bóc tách phát hiện\n& bằng chứng", False, TEAL_ACCENT),
    ]
    for i, (t, s, is_h, acc) in enumerate(row2):
        x = 0.54 + i * (nw + gap)
        _draw_node(x, row2_y, nw, nh, t, s, is_hitl=is_h, accent=acc)
        if i < len(row2) - 1:
            # Left-pointing arrow from right node to left node
            arr = slide.shapes.add_shape(
                MSO_SHAPE.LEFT_ARROW, Inches(x + nw + 0.05), Inches(row2_y + 0.34), Inches(0.18), Inches(0.20)
            )
            arr.fill.solid()
            arr.fill.fore_color.rgb = TEAL_ACCENT if i >= 2 else HUST_RED
            arr.line.fill.background()

    # Loop-back & Re-search annotation inside diagram box
    add_textbox(
        slide,
        left=0.52,
        top=3.64,
        width=8.95,
        height=0.58,
        text=(
            "Chu trình phản tư: Reflector đánh giá độ phủ (Coverage < 0.75 & loop < 3) → quay lại Searcher mở rộng truy vấn.\n"
            "Chỉnh sửa hậu kỳ (v1.1): HITL 3 hỗ trợ Surgical Edit (≤ 2 lượt), Rollback, Bounded Re-Search (≤ 1) & dịch VI/EN."
        ),
        font_size=11.2,
        color=INK_DARK,
        line_spacing=1.18,
    )

    # Panel 2: 3 Databases + LLM/Guardrail Layer (4 clean cards at y = 4.52..6.76)
    cards = [
        (
            "PostgreSQL 15",
            "Trạng thái & Lịch sử",
            "6 bảng ORM + AsyncPostgresSaver (checkpoint khôi phục sau F5) + snapshot phiên bản báo cáo.",
            HUST_RED,
        ),
        (
            "Qdrant (768d)",
            "Vector Retrieval",
            "Lưu chunk cấu trúc (Markdown/Bảng) cùng metadata ưu tiên; lọc cứng session_id mọi truy vấn.",
            TEAL_ACCENT,
        ),
        (
            "Neo4j (Pluggable)",
            "Đồ thị Tri thức",
            "4 loại nút (Nguồn, Khái niệm, Tác giả, Phát hiện); ghi idempotent bằng MERGE gắn session_id.",
            HUST_GOLD,
        ),
        (
            "LLMService & Guard",
            "Điều phối & An toàn",
            "Đa nhà cung cấp (Gemini / Claude / OpenAI qua .env), SessionBudget 150k, chống SSRF & Injection.",
            HUST_RED_DARK,
        ),
    ]
    cw = 2.20
    cgap = 0.165
    for idx, (title, sub, desc, accent) in enumerate(cards):
        x = 0.35 + idx * (cw + cgap)
        add_rect(
            slide, left=x, top=4.52, width=cw, height=2.24,
            fill=WHITE, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.07,
        )
        add_rect(slide, left=x, top=4.52, width=cw, height=0.09, fill=accent)
        add_textbox(
            slide, left=x + 0.12, top=4.68, width=cw - 0.24, height=0.30,
            text=title, font_size=13.0, bold=True, color=accent if accent != HUST_GOLD else HUST_RED_DARK,
        )
        add_textbox(
            slide, left=x + 0.12, top=4.96, width=cw - 0.24, height=0.24,
            text=sub, font_size=10.5, bold=True, color=INK_LIGHT,
        )
        add_textbox(
            slide, left=x + 0.12, top=5.24, width=cw - 0.24, height=1.44,
            text=desc, font_size=11.4, color=INK_DARK, line_spacing=1.18,
        )

    add_slide_number(slide, 4)


# ---------------------------------------------------------------------------
# Slide 5: Bảng chuyển hóa v1.0 -> v1.1 (4 hạn chế -> 4 giải pháp P1-P4)
# ---------------------------------------------------------------------------
def build_slide_05_v1_to_v1_1(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "3. Chuyển hóa v1.0 → v1.1: Từ 4 Hạn chế đến 4 Giải pháp")

    rows = [
        ("Khối", "Hạn chế ghi nhận ở v1.0", "Giải pháp nâng cấp trong v1.1", "Kiểm chứng thực tế"),
        (
            "P1\nDocker &\nFont PDF",
            "Docker Prod cần hoàn thiện healthcheck; PDF xuất tiếng Việt dễ vỡ dấu.",
            "Chuẩn hóa 5 container Production (Frontend Alpine 15.3 MB, Backend non-root) & nhúng font DejaVu subsetting.",
            "5/5 container healthy;\nPDF tiếng Việt chuẩn dấu.",
        ),
        (
            "P2\nPDF dài &\nChunking",
            "Cắt văn bản cố định làm gãy bảng số liệu; PDF dài mất phần Results/Conclusion.",
            "Chunking cấu trúc Markdown/Table giữ header bảng; ưu tiên học thuật (12 chunk/PDF) & Upload-first UI.",
            "$0 chi phí API thêm;\nPASS 100% test chunking.",
        ),
        (
            "P3\nGuardrail\n& HITL 1",
            "Chưa chặn câu hỏi ngoài CNTT; kế hoạch HITL 1 thiếu ngữ cảnh cho người mới.",
            "Input/Domain Guardrail 2 tầng; 3 chế độ mục tiêu khảo sát; giải thích (rationale) & Replan tại HITL 1.",
            "Chặn ngoài ngành tức thì;\ndẫn dắt người mới rõ ràng.",
        ),
        (
            "P4\nHITL 3 &\nSong ngữ",
            "Sửa báo cáo phải viết lại cả bài; chưa hỗ trợ song ngữ ENG/VIE.",
            "Surgical Section Edit, Rollback/Diff, Bounded Re-Search (≤ 1 lượt) & Song ngữ ENG/VIE giữ [^REF_X].",
            "Bảo toàn 100% [^REF_X];\nngân sách kiểm soát chặt.",
        ),
    ]

    tbl_shape = slide.shapes.add_table(len(rows), 4, Inches(0.35), Inches(0.92), Inches(9.30), Inches(4.82))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(1.12)
    tbl.columns[1].width = Inches(2.58)
    tbl.columns[2].width = Inches(3.52)
    tbl.columns[3].width = Inches(2.08)

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            if r_idx == 0:
                _style_cell(cell, val, font_size=12.4, bold=True, color=WHITE, fill=HUST_RED, align=PP_ALIGN.CENTER if c_idx == 0 else PP_ALIGN.LEFT)
            else:
                bg = BG_CARD if r_idx % 2 == 1 else WHITE
                if c_idx == 0:
                    _style_cell(cell, val, font_size=11.8, bold=True, color=HUST_RED_DARK, fill=HUST_RED_SOFT, align=PP_ALIGN.CENTER)
                elif c_idx == 3:
                    _style_cell(cell, val, font_size=11.6, bold=True, color=TEAL_ACCENT, fill=TEAL_SOFT if r_idx % 2 == 1 else WHITE)
                else:
                    _style_cell(cell, val, font_size=11.8, bold=False, color=INK_DARK, fill=bg)

    _add_takeaway_strip(
        slide,
        left=0.35,
        top=5.92,
        width=9.30,
        height=0.78,
        lead="Bổ sung hậu P5 trên main: ",
        body="Thiết kế lại toàn bộ UI Light Academic (Inter + Source Serif 4), vá lỗi CitationGuard với trang anti-bot (403/429), thêm tùy chọn OpenAI & tạm dừng timeout khi chờ HITL.",
        accent=TEAL_ACCENT,
        fill=TEAL_SOFT,
        font_size=12.0,
    )
    add_slide_number(slide, 5)


# ---------------------------------------------------------------------------
# Slide 6: Chi tiết nâng cấp P2 (Chunking cấu trúc & PDF dài, $0 API)
# ---------------------------------------------------------------------------
def build_slide_06_p2_chunking(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "4. Nâng cấp P2: Chunking Cấu trúc & PDF Dài ($0 API)")

    # Left: 3-Step Structural Pipeline
    add_rect(slide, left=0.35, top=0.92, width=4.68, height=0.42, fill=HUST_RED, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=0.48, top=0.95, width=4.42, height=0.36,
        text="Cơ chế Xử lý Cấu trúc Thuần Thuật toán ($0 LLM)",
        font_size=13.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )

    steps = [
        (
            "1. Tách theo Heading & Bảo toàn Bảng",
            "Phân tách theo H1–H3 bằng pymupdf4llm; nếu bảng Markdown vượt ngưỡng ký tự sẽ tự nhân bản dòng tiêu đề (header) sang mảnh kế tiếp.",
            HUST_RED,
        ),
        (
            "2. Xếp hạng Ưu tiên Mục Học thuật",
            "Gán trọng số cao cho Abstract, Methodology, Results, Discussion & Conclusion; loại nhiễu phần References / Acknowledgments dài.",
            HUST_GOLD,
        ),
        (
            "3. Ngân sách PDF 12 Chunks + Preview",
            "Nâng trần từ 6 lên 12 chunks cho PDF người dùng tải lên; sinh Structural Preview (Tiêu đề + Mục lục + Abstract) cấp sớm cho Planner.",
            TEAL_ACCENT,
        ),
    ]
    sy = 1.48
    sh_h = 1.32
    sgap = 0.14
    for title, desc, accent in steps:
        add_rect(
            slide, left=0.35, top=sy, width=4.68, height=sh_h,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.06,
        )
        add_rect(slide, left=0.35, top=sy, width=0.09, height=sh_h, fill=accent)
        add_textbox(
            slide, left=0.56, top=sy + 0.08, width=4.34, height=0.30,
            text=title, font_size=13.0, bold=True, color=INK_DARK,
        )
        add_textbox(
            slide, left=0.56, top=sy + 0.40, width=4.34, height=0.86,
            text=desc, font_size=12.0, color=INK_MUTED, line_spacing=1.18,
        )
        sy += sh_h + sgap

    # Right: Upload-first Flow + Security & Verification
    add_rect(slide, left=5.23, top=0.92, width=4.42, height=0.42, fill=TEAL_ACCENT, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=5.36, top=0.95, width=4.16, height=0.36,
        text="Luồng Upload-first & Kiểm chứng P2",
        font_size=13.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(
        slide, left=5.23, top=1.48, width=4.42, height=4.24,
        fill=TEAL_SOFT, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.06,
    )
    _add_bullets(
        slide,
        left=5.42,
        top=1.66,
        width=4.06,
        height=3.92,
        items=[
            (
                "Upload-first ngay màn Nhập đề tài: ",
                "Người dùng đính kèm PDF trong Tùy chọn nâng cao ngay khi tạo phiên — Planner đọc Structural Preview trước khi lập kế hoạch.",
            ),
            (
                "An toàn file tải lên: ",
                "Kiểm tra magic bytes %PDF-, giới hạn ≤ 25 MB, chuẩn hóa tên file chống path traversal, lưu ngoài web root.",
            ),
            (
                "Phát hiện PDF scan: ",
                "Tự cảnh báo rõ khi tài liệu thiếu lớp văn bản thay vì im lặng sinh dữ liệu rỗng.",
            ),
            (
                "Kiểm thử tự động 100% offline: ",
                "Bộ test_v1_1_chunking.py xác nhận giữ header bảng, xếp hạng đúng mục học thuật & tương thích ngược hoàn toàn với v1.0.",
            ),
        ],
        font_size=12.4,
        space_after=9.0,
        line_spacing=1.18,
        bullet_color=TEAL_ACCENT,
    )

    # Bottom 3 KPI chips
    chips = [
        ("Chi phí API phát sinh: $0", HUST_RED_SOFT, HUST_RED_DARK),
        ("Ngân sách PDF: 12 chunks ưu tiên", TEAL_SOFT, TEAL_ACCENT),
        ("Bảng Markdown: giữ 100% header", HUST_GOLD_SOFT, HUST_RED_DARK),
    ]
    cw = 2.98
    for i, (txt, bg, tc) in enumerate(chips):
        add_pill_badge(
            slide, left=0.35 + i * (cw + 0.18), top=5.96, width=cw, height=0.54,
            text=txt, fill=bg, text_color=tc, font_size=11.6, bold=True,
        )

    add_slide_number(slide, 6)


# ---------------------------------------------------------------------------
# Slide 7: Chi tiết nâng cấp P3 (Guardrail 2 tầng & HITL 1 thân thiện)
# ---------------------------------------------------------------------------
def build_slide_07_p3_guardrail_hitl1(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "5. Nâng cấp P3: Guardrail 2 Tầng & HITL 1 Thân thiện")

    # LEFT: 2-Tier Input/Domain Guardrail
    add_rect(slide, left=0.35, top=0.92, width=4.54, height=0.42, fill=HUST_RED, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=0.46, top=0.95, width=4.32, height=0.36,
        text="Input & Domain Guardrail 2 Tầng",
        font_size=12.8, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )

    # Tier 1 box
    add_rect(
        slide, left=0.35, top=1.48, width=4.54, height=1.74,
        fill=BG_CARD, border=HUST_RED, border_pt=1.1, rounded=True, corner_radius=0.06,
    )
    add_pill_badge(
        slide, left=0.50, top=1.60, width=2.15, height=0.28,
        text="TẦNG 1 · QUY TẮC (< 1ms, $0)", fill=HUST_RED, text_color=WHITE, font_size=9.5,
    )
    _add_bullets(
        slide, left=0.50, top=1.96, width=4.24, height=1.18,
        items=[
            ("Chặn đầu vào bất hợp lệ: ", "Câu rỗng, > 2.000 ký tự, mẫu Prompt Injection rõ ràng."),
            ("Lọc nhanh ngoài miền: ", "Chặn tức thì yêu cầu thuần đời sống/phi CNTT trước khi tốn token."),
        ],
        font_size=12.0, space_after=5.0, line_spacing=1.15, bullet_color=HUST_RED,
    )

    _add_arrow_down(slide, left=2.50, top=3.29, width=0.24, height=0.22, fill=HUST_GOLD)

    # Tier 2 box
    add_rect(
        slide, left=0.35, top=3.58, width=4.54, height=2.16,
        fill=HUST_GOLD_SOFT, border=HUST_GOLD, border_pt=1.1, rounded=True, corner_radius=0.06,
    )
    add_pill_badge(
        slide, left=0.50, top=3.70, width=2.55, height=0.28,
        text="TẦNG 2 · NGỮ NGHĨA (LLM NHẸ)", fill=HUST_GOLD, text_color=INK_DARK, font_size=9.5,
    )
    _add_bullets(
        slide, left=0.50, top=4.06, width=4.24, height=1.58,
        items=[
            ("Xử lý đề tài liên ngành: ", "Chấp nhận AI trong Y tế / Tài chính theo góc độ CNTT & thuật toán."),
            ("Từ chối lịch sự + Gợi ý: ", "Với đề tài ngoài ngành, trả về lý do rõ và 2–3 hướng viết lại chuẩn CNTT."),
            ("Fail-safe có kiểm soát: ", "Tránh khóa nhầm câu hỏi học thuật hợp lệ."),
        ],
        font_size=12.0, space_after=5.0, line_spacing=1.15, bullet_color=HUST_RED_DARK,
    )

    # RIGHT: Friendly HITL 1
    add_rect(slide, left=5.11, top=0.92, width=4.54, height=0.42, fill=TEAL_ACCENT, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=5.22, top=0.95, width=4.32, height=0.36,
        text="HITL 1 Thân thiện Người mới & Replan",
        font_size=12.8, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(
        slide, left=5.11, top=1.48, width=4.54, height=4.26,
        fill=TEAL_SOFT, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.06,
    )
    _add_bullets(
        slide, left=5.30, top=1.66, width=4.16, height=3.94,
        items=[
            (
                "3 Chế độ Mục tiêu khảo sát: ",
                "Nhập môn & Tổng quan · So sánh Kỹ thuật · Phản biện & Khoảng trống — tự định hướng dàn ý & câu hỏi phụ.",
            ),
            (
                "Giải thích mục đích (Rationale): ",
                "Mỗi câu hỏi phụ kèm 1 dòng giải thích 'Vì sao cần tìm ý này?' giúp sinh viên dễ duyệt hoặc bỏ bớt.",
            ),
            (
                "Đề xuất lại kế hoạch (Replan): ",
                "Thay vì tự gõ từng câu hỏi, người dùng chỉ cần nhập góp ý ngắn → Planner lập kế hoạch mới trước khi Search.",
            ),
            (
                "Tự động bỏ qua khi cần: ",
                "Vẫn giữ tùy chọn auto-approve cho người dùng nâng cao muốn chạy nhanh.",
            ),
        ],
        font_size=12.4,
        space_after=9.0,
        line_spacing=1.18,
        bullet_color=TEAL_ACCENT,
    )

    _add_takeaway_strip(
        slide,
        left=0.35,
        top=5.94,
        width=9.30,
        height=0.72,
        lead="Giá trị thực tế: ",
        body="Loại bỏ phiên chạy lạc đề ngay từ bước 0 và giảm rào cản thao tác tại chốt HITL 1 mà vẫn giữ nguyên kiến trúc node interrupt() độc lập.",
        accent=HUST_RED,
        fill=HUST_RED_SOFT,
        font_size=12.5,
    )
    add_slide_number(slide, 7)


# ---------------------------------------------------------------------------
# Slide 8: Chi tiết nâng cấp P4 (HITL 3 Surgical Edit, Rollback, Re-Search, Song ngữ)
# ---------------------------------------------------------------------------
def build_slide_08_p4_hitl3_bilingual(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "6. Nâng cấp P4: HITL 3 Surgical Edit, Re-Search & Song ngữ")

    pillars = [
        (
            "1. Sửa cục bộ từng mục (Surgical Edit)",
            HUST_RED,
            HUST_RED_SOFT,
            [
                ("Chọn đúng chương/mục cần sửa: ", "Chỉ gọi LLM biên tập phần được chỉ định, giữ nguyên toàn bộ các mục đã đạt yêu cầu."),
                ("Tiết kiệm token & tránh hỏng bố cục: ", "Không viết lại toàn văn; mọi thẻ [^REF_X] ngoài vùng sửa giữ nguyên tuyệt đối."),
            ],
        ),
        (
            "2. Lịch sử Phiên bản, Diff & Rollback",
            TEAL_ACCENT,
            TEAL_SOFT,
            [
                ("Snapshot tự động trong PostgreSQL: ", "Lưu đầy đủ revision_no, nội dung và ghi chú cho mỗi lượt chỉnh sửa HITL 3."),
                ("So sánh Diff & Khôi phục 1 chạm: ", "Người dùng xem khác biệt trực tiếp và quay về phiên bản trước nếu bản mới chưa ưng ý."),
            ],
        ),
        (
            "3. Tìm bổ sung có giới hạn (Bounded Re-Search)",
            HUST_GOLD,
            HUST_GOLD_SOFT,
            [
                ("Bổ sung dẫn chứng đúng chỗ thiếu: ", "Khi duyệt báo cáo phát hiện thiếu số liệu/bài báo mới, cho phép tìm bổ sung tối đa 1 lượt."),
                ("Cô lập nguồn an toàn: ", "Nguồn mới gán nối tiếp [^REF_X], không ghi đè nguồn cũ và vẫn qua Citation Guardrail."),
            ],
        ),
        (
            "4. Song ngữ ENG/VIE (A + B) & PDF Tiếng Việt",
            HUST_RED_DARK,
            BG_CARD,
            [
                ("Hai chế độ linh hoạt (A + B): ", "Chọn ngôn ngữ gốc khi tạo phiên (A) hoặc dịch chéo VI ↔ EN ngay trên báo cáo hoàn chỉnh (B)."),
                ("Kiểm định khóa & Font chuẩn: ", "Tự kiểm bảo toàn 100% [^REF_X] sau dịch; xuất PDF nhúng font DejaVu hiển thị sắc nét dấu tiếng Việt."),
            ],
        ),
    ]

    cw = 4.54
    ch = 2.34
    gx = 0.22
    gy = 0.18
    for idx, (title, accent, body_bg, items) in enumerate(pillars):
        r, c = divmod(idx, 2)
        x = 0.35 + c * (cw + gx)
        y = 0.92 + r * (ch + gy)

        add_rect(
            slide, left=x, top=y, width=cw, height=ch,
            fill=body_bg, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.06,
        )
        add_rect(slide, left=x, top=y, width=cw, height=0.40, fill=accent)
        add_textbox(
            slide, left=x + 0.14, top=y + 0.03, width=cw - 0.28, height=0.34,
            text=title, font_size=12.4, bold=True,
            color=WHITE if accent != HUST_GOLD else INK_DARK,
            valign=MSO_ANCHOR.MIDDLE,
        )
        _add_bullets(
            slide, left=x + 0.14, top=y + 0.48, width=cw - 0.26, height=ch - 0.56,
            items=items, font_size=12.0, space_after=6.5, line_spacing=1.16,
            bullet_color=accent if accent != HUST_GOLD else HUST_RED_DARK,
        )

    _add_takeaway_strip(
        slide,
        left=0.35,
        top=5.94,
        width=9.30,
        height=0.72,
        lead="Rào chắn hội tụ: ",
        body="Mọi thao tác chỉnh sửa tại HITL 3 đều tái kiểm Citation Guardrail và giữ trần cứng ≤ 2 lượt viết lại (chặn lượt thứ 3 bằng HTTP 409).",
        accent=TEAL_ACCENT,
        fill=TEAL_SOFT,
        font_size=12.5,
    )
    add_slide_number(slide, 8)


# ---------------------------------------------------------------------------
# Slide 9: Minh chứng Giao diện v1.1 (4 desktop w1440 landscape screenshots)
# ---------------------------------------------------------------------------
def build_slide_09_ui_showcase(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT_MIN, clear_placeholders=True)
    add_header_title(slide, "7. Minh chứng Giao diện v1.1 (Light Academic Redesign)")

    add_textbox(
        slide,
        left=0.35,
        top=0.90,
        width=9.30,
        height=0.26,
        text="Thiết kế tối giản chuẩn học thuật: font cục bộ Inter + Source Serif 4 + JetBrains Mono, 0 emoji/gradient, 100% nhãn tiếng Việt.",
        font_size=11.2,
        italic=True,
        color=INK_MUTED,
    )

    shots = [
        (
            IMG_UI / "01_input.png",
            "1. Nhập đề tài & Upload PDF",
            "Segmented control mục tiêu/độ sâu/ngôn ngữ & Upload PDF.",
        ),
        (
            IMG_UI / "03_hitl2_sources.png",
            "2. Duyệt nguồn (HITL 2 Sheet)",
            "Lọc Tier/năm, làm sạch snippet, nút Chọn gợi ý Tier 1–2.",
        ),
        (
            IMG_UI / "06b_report_citation.png",
            "3. Báo cáo 3 cột & Trích dẫn",
            "Mục lục sticky · Serif 4 + chip [^REF_X] · Rail nguồn & VI/EN.",
        ),
        (
            IMG_UI / "07b_graph_selected.png",
            "4. Đồ thị Tri thức tương tác",
            "Nền sáng, phân biệt hình dạng (mù màu), quan hệ tiếng Việt.",
        ),
    ]

    cw = 4.56
    ch = 2.71
    gx = 0.18
    gy = 0.12
    for idx, (img_path, title, desc) in enumerate(shots):
        r, c = divmod(idx, 2)
        x = 0.35 + c * (cw + gx)
        y = 1.22 + r * (ch + gy)

        # Card container
        add_rect(
            slide, left=x, top=y, width=cw, height=ch,
            fill=WHITE, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.05,
        )
        # Image area (width=4.44, height=2.12 -> fits 1.60 landscape cleanly)
        _add_fitted_picture(
            slide,
            img_path,
            box_left=x + 0.06,
            box_top=y + 0.06,
            box_w=cw - 0.12,
            box_h=2.12,
            pad=0.02,
            frame_fill=SLATE_SOFT,
            frame_border=BORDER_GRAY,
            border_pt=0.5,
        )
        # Caption strip at bottom of card
        add_textbox(
            slide, left=x + 0.12, top=y + 2.21, width=cw - 0.24, height=0.23,
            text=title, font_size=11.4, bold=True, color=HUST_RED_DARK,
        )
        add_textbox(
            slide, left=x + 0.12, top=y + 2.44, width=cw - 0.24, height=0.22,
            text=desc, font_size=9.6, color=INK_MUTED,
        )

    add_slide_number(slide, 9)


# ---------------------------------------------------------------------------
# Slide 10: Kết quả Thực nghiệm Benchmark 30 runs & Cải thiện v1.1
# ---------------------------------------------------------------------------
def build_slide_10_benchmark(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT_MIN, clear_placeholders=True)
    add_header_title(slide, "8. Thực nghiệm Benchmark 30 Runs & Đối chiếu NFR")

    # Main High-DPI chart (1928x958, ratio 2.013 -> own built-in card frame, no double border!)
    _add_fitted_picture(
        slide,
        IMG_W8 / "04_w65_v1_vs_v2_and_nfr.png",
        box_left=0.35,
        box_top=0.90,
        box_w=9.30,
        box_h=4.62,
        pad=0.0,
        frame_border=None,
    )

    # Bottom 2 balanced takeaway boxes (Rule 8 compliant!)
    add_rect(
        slide, left=0.35, top=5.64, width=4.56, height=1.14,
        fill=TEAL_SOFT, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.06,
    )
    add_rect(slide, left=0.35, top=5.64, width=0.08, height=1.14, fill=TEAL_ACCENT)
    add_textbox(
        slide, left=0.52, top=5.70, width=4.30, height=0.26,
        text="Đạt & Vượt 6/8 NFR (30 runs v1.0/v2 đóng băng)",
        font_size=11.8, bold=True, color=TEAL_ACCENT,
    )
    add_textbox(
        slide, left=0.52, top=5.96, width=4.30, height=0.76,
        text="Citation Validity 100% (chặn 37 link chết, 4 REF ảo, 17 câu thiếu nguồn); TC10 Refusal 100%; ANL 2.10; Trễ 138.7s; Chi phí $0.0359 (rẻ 2.8×).",
        font_size=11.2, color=INK_DARK, line_spacing=1.15,
    )

    add_rect(
        slide, left=5.09, top=5.64, width=4.56, height=1.14,
        fill=HUST_GOLD_SOFT, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.06,
    )
    add_rect(slide, left=5.09, top=5.64, width=0.08, height=1.14, fill=HUST_GOLD)
    add_textbox(
        slide, left=5.26, top=5.70, width=4.30, height=0.26,
        text="Minh bạch 2 giới hạn & Hướng tác động của v1.1",
        font_size=11.8, bold=True, color=HUST_RED_DARK,
    )
    add_textbox(
        slide, left=5.26, top=5.96, width=4.30, height=0.76,
        text="Faithfulness 78.9% (<95%) & SRR tự động 60.9% (<85%, không HITL 2). Bản v1.1 tối ưu chunking/lọc nguồn/model — chưa chạy lại 30 runs mới.",
        font_size=11.2, color=INK_DARK, line_spacing=1.15,
    )

    add_slide_number(slide, 10)


# ---------------------------------------------------------------------------
# Slide 11: Ablation Study chứng minh 3 thành phần lõi
# ---------------------------------------------------------------------------
def build_slide_11_ablation(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT_MIN, clear_placeholders=True)
    add_header_title(slide, "9. Ablation Study: Chứng minh 3 Thành phần Lõi")

    # High-DPI chart (1928x1100, ratio 1.753 -> own built-in card frame, no double border!)
    _add_fitted_picture(
        slide,
        IMG_W8 / "03_w64_ablation_comparison.png",
        box_left=0.35,
        box_top=0.90,
        box_w=9.30,
        box_h=5.20,
        pad=0.0,
        frame_border=None,
    )

    _add_takeaway_strip(
        slide,
        left=0.35,
        top=6.18,
        width=9.30,
        height=0.60,
        lead="Khẳng định thiết kế: ",
        body="Reflector nâng Coverage +35.5% & Faithfulness +8.53 pp; Citation Guard khóa 100% trích dẫn hợp lệ; 3 node HITL chỉ tốn thêm +3.4s & +$0.0012/phiên.",
        accent=HUST_RED,
        fill=HUST_RED_SOFT,
        font_size=11.8,
    )
    add_slide_number(slide, 11)


# ---------------------------------------------------------------------------
# Slide 12: Cổng chất lượng CI, Bảo mật 10/10 & Docker Production 5/5
# ---------------------------------------------------------------------------
def build_slide_12_quality_ops(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "10. Cổng Chất lượng CI, Bảo mật 10/10 & Docker Prod 5/5")

    kpis = [
        ("166 / 166", "Unit Tests offline PASS\n(124 v1.0 + 42 v1.1/ops)", HUST_RED),
        ("5 / 5 PASS", "Playwright Browser E2E\n(Chromium headless)", HUST_GOLD),
        ("10 / 10 PASS", "Kiểm toán Bảo mật\n(0 secret, npm audit = 0)", TEAL_ACCENT),
        ("5 / 5 HEALTHY", "Docker Prod Containers\n(Frontend chỉ 15.3 MB)", HUST_RED_DARK),
    ]
    kw = 2.22
    kgap = 0.14
    for idx, (num, label, accent) in enumerate(kpis):
        x = 0.35 + idx * (kw + kgap)
        add_rect(
            slide, left=x, top=0.92, width=kw, height=1.34,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.08,
        )
        add_rect(slide, left=x, top=0.92, width=kw, height=0.09, fill=accent)
        add_textbox(
            slide, left=x + 0.08, top=1.08, width=kw - 0.16, height=0.46,
            text=num, font_size=19.5, bold=True,
            color=accent if accent != HUST_GOLD else HUST_RED_DARK,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
        )
        add_textbox(
            slide, left=x + 0.08, top=1.56, width=kw - 0.16, height=0.64,
            text=label, font_size=11.0, color=INK_MUTED, align=PP_ALIGN.CENTER, line_spacing=1.15,
        )

    # Left Card: Automated CI & Verification
    add_rect(slide, left=0.35, top=2.46, width=4.54, height=0.42, fill=HUST_RED, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=0.46, top=2.49, width=4.32, height=0.36,
        text="Kiểm thử Tự động & Phân tích Tĩnh (CI)",
        font_size=13.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(
        slide, left=0.35, top=2.96, width=4.54, height=3.74,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.06,
    )
    _add_bullets(
        slide, left=0.52, top=3.14, width=4.20, height=3.42,
        items=[
            ("Phân tích tĩnh 0 lỗi: ", "Ruff (gồm quy tắc bảo mật Bandit S), Mypy strict trên 80 file, tsc -b, Vite build & Oxlint."),
            ("100% Unit Test offline: ", "Chặn socket mạng, dùng LLM giả lập → kiểm thử nhanh, lặp lại ổn định và $0 chi phí CI."),
            ("5 kịch bản E2E thật: ", "Happy Path 3 HITL, Hủy phiên, Chặn viết lại lượt 3 (409), Khôi phục sau F5 & UI v1.1."),
            ("Chế độ Demo Offline: ", "Tích hợp 3 golden runs đóng băng đảm bảo trình diễn mượt ngay cả khi mất mạng."),
        ],
        font_size=12.4, space_after=8.5, line_spacing=1.18, bullet_color=HUST_RED,
    )

    # Right Card: Docker Production & Security Hardening
    add_rect(slide, left=5.11, top=2.46, width=4.54, height=0.42, fill=TEAL_ACCENT, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=5.22, top=2.49, width=4.32, height=0.36,
        text="Vận hành Docker Production & Hardening",
        font_size=13.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(
        slide, left=5.11, top=2.96, width=4.54, height=3.74,
        fill=TEAL_SOFT, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.06,
    )
    _add_bullets(
        slide, left=5.28, top=3.14, width=4.20, height=3.42,
        items=[
            ("Triển khai 1 lệnh duy nhất: ", "postgres, qdrant, neo4j, backend & frontend Nginx tự chạy Alembic migration và cùng đạt healthy."),
            ("Bảo mật 10/10 hạng mục: ", "Chống SSRF theo từng hop redirect, Rate-limit 60 req/phút chống giả mạo X-Forwarded-For, user non-root."),
            ("Bền bỉ thời gian thực: ", "Tạm dừng đồng hồ timeout khi chờ người duyệt HITL (active_seconds), WebSocket reconnect mượt."),
            ("Độc lập nhà cung cấp LLM: ", "Chuyển đổi Gemini / Claude / OpenAI qua .env không cần sửa code lõi (chi tiết ở Backup B3)."),
        ],
        font_size=12.4, space_after=8.5, line_spacing=1.18, bullet_color=TEAL_ACCENT,
    )

    add_slide_number(slide, 12)


# ---------------------------------------------------------------------------
# Slide 13: Đóng góp chính, Hạn chế trung thực & Hướng phát triển
# ---------------------------------------------------------------------------
def build_slide_13_conclusion(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "11. Đóng góp Chính, Hạn chế Trung thực & Hướng Phát triển")

    cols = [
        (
            "Đóng góp Chính (v1.1)",
            TEAL_ACCENT,
            TEAL_SOFT,
            [
                ("Hệ thống Full-Stack hoàn chỉnh: ", "LangGraph 10 node, 3 chốt HITL độc lập, 3 CSDL & giao diện Light Academic."),
                ("4 nâng cấp thực dụng: ", "Chunking cấu trúc ($0), Guardrail 2 tầng, Surgical Edit/Rollback/Re-Search & Song ngữ ENG/VIE."),
                ("Thực nghiệm khoa học: ", "45 runs với Claude Judge độc lập, hiệu chỉnh 30 nhãn mù & Ablation 3 lõi."),
                ("Chuẩn kỹ nghệ: ", "166 unit + 5 E2E, Bảo mật 10/10, Docker Prod 5/5 healthy."),
            ],
        ),
        (
            "Hạn chế Trung thực",
            HUST_GOLD,
            HUST_GOLD_SOFT,
            [
                ("Faithfulness & SRR tự động: ", "Trên v1.0 đạt 78.9% (< 95%) và 60.9% (< 85%) khi chạy Flash hoàn toàn tự động."),
                ("Chưa chạy lại 30 runs v1.1: ", "Số liệu benchmark thuộc mốc v1.0/v2 đóng băng; v1.1 mới kiểm chứng bằng test offline & live smoke."),
                ("Chưa có OCR & OAuth: ", "PDF scan dạng ảnh mới dừng ở mức phát hiện cảnh báo; chưa có xác thực đa người dùng."),
            ],
        ),
        (
            "Hướng Phát triển (v2.0)",
            HUST_RED,
            HUST_RED_SOFT,
            [
                ("Định tuyến Model hỗn hợp: ", "Dùng Flash cho tìm kiếm/lọc và Claude/Pro/GPT mạnh hơn cho Synthesizer để đẩy Faithfulness ≥ 90%."),
                ("Chạy lại Benchmark v1.1: ", "Đo định lượng mức tăng SRR/Faithfulness từ Chunking P2 và lọc nguồn HITL 2."),
                ("Mở rộng thực chiến: ", "Tích hợp OCR cho PDF scan, học sở thích lọc nguồn (UC-13) và triển khai Cloud HTTPS + OAuth2."),
            ],
        ),
    ]

    cw = 2.98
    cgap = 0.18
    for idx, (title, accent, bg, items) in enumerate(cols):
        x = 0.35 + idx * (cw + cgap)
        add_rect(slide, left=x, top=0.92, width=cw, height=0.44, fill=accent, rounded=True, corner_radius=0.12)
        add_textbox(
            slide, left=x + 0.10, top=0.95, width=cw - 0.20, height=0.38,
            text=title, font_size=13.0, bold=True,
            color=WHITE if accent != HUST_GOLD else INK_DARK,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
        )
        add_rect(
            slide, left=x, top=1.44, width=cw, height=5.28,
            fill=bg, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.06,
        )
        _add_bullets(
            slide, left=x + 0.14, top=1.60, width=cw - 0.26, height=4.98,
            items=items, font_size=12.1, space_after=9.0, line_spacing=1.18,
            bullet_color=accent if accent != HUST_GOLD else HUST_RED_DARK,
        )

    add_slide_number(slide, 13)


# ---------------------------------------------------------------------------
# Slide 14: Trân trọng Cảm ơn & Q&A
# ---------------------------------------------------------------------------
def build_slide_14_thank_you(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_THANKYOU, clear_placeholders=True)

    add_pill_badge(
        slide, left=4.05, top=1.66, width=3.05, height=0.38,
        text="PROJECT 3  ·  BÁO CÁO CUỐI KỲ v1.1", fill=HUST_RED_SOFT, text_color=HUST_RED_DARK, font_size=11.0,
    )
    add_textbox(
        slide, left=4.05, top=2.20, width=5.45, height=0.92,
        text="TRÂN TRỌNG CẢM ƠN!",
        font_size=34, bold=True, color=HUST_RED,
    )
    add_rect(slide, left=4.05, top=3.18, width=1.90, height=0.06, fill=HUST_RED)
    add_rect(slide, left=6.02, top=3.18, width=0.82, height=0.06, fill=HUST_GOLD)

    add_textbox(
        slide,
        left=4.05,
        top=3.48,
        width=5.45,
        height=0.90,
        text=(
            "Kính mong nhận được ý kiến nhận xét và câu hỏi trao đổi từ\n"
            "Hội đồng và Giảng viên hướng dẫn TS. Nguyễn Thị Oanh."
        ),
        font_size=14.0,
        color=INK_DARK,
        line_spacing=1.30,
    )

    add_rect(
        slide, left=4.05, top=4.62, width=5.40, height=1.64,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=0.95, rounded=True, corner_radius=0.07,
    )
    add_rect(slide, left=4.05, top=4.62, width=0.09, height=1.64, fill=HUST_RED)
    add_textbox(
        slide,
        left=4.30,
        top=4.76,
        width=5.02,
        height=1.38,
        text=(
            "Nhóm thực hiện: Nguyễn Đình Hoàng & Lục Anh Tuấn\n"
            "Đề tài: MOWSIS — AI Deep Research Agent (v1.1)\n"
            "Mã nguồn: github.com/hoangthcslt/PROJECT3_Deep_Research_Agent"
        ),
        font_size=12.4,
        color=INK_MUTED,
        line_spacing=1.38,
    )

    add_textbox(
        slide,
        left=4.05,
        top=6.42,
        width=5.40,
        height=0.44,
        text="Backup Slides phục vụ Q&A:  B1 Hiệu chỉnh Judge (W6-2)  ·  B2 Sơ đồ CSDL  ·  B3 Chi tiết 10 mục Bảo mật",
        font_size=10.2,
        italic=True,
        color=INK_LIGHT,
    )
    add_slide_number(slide, 14, color=HUST_RED)


# ---------------------------------------------------------------------------
# Backup Slide 15 (B1): Hiệu chỉnh Judge W6-2
# ---------------------------------------------------------------------------
def build_backup_b1_judge_calibration(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT_MIN, clear_placeholders=True)
    _add_backup_header(slide, "Backup B1 · Hiệu chỉnh LLM-as-a-Judge (W6-2)", "BACKUP · B1")

    _add_fitted_picture(
        slide,
        IMG_W8 / "02_w62_calibration_confusion.png",
        box_left=0.35,
        box_top=0.90,
        box_w=9.30,
        box_h=4.34,
        pad=0.0,
        frame_border=None,
    )

    add_rect(
        slide, left=0.35, top=5.38, width=9.30, height=1.38,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=0.9, rounded=True, corner_radius=0.06,
    )
    add_rect(slide, left=0.35, top=5.38, width=0.09, height=1.38, fill=TEAL_ACCENT)
    _add_bullets(
        slide, left=0.56, top=5.48, width=8.96, height=1.22,
        items=[
            ("Chống thiên vị tự chấm: ", "Agent dùng Gemini 2.5 Flash còn Judge dùng Claude Sonnet độc lập; kiểm định bằng 30 luận điểm gán nhãn mù (Raw Agreement 73.33%, Recall 91.67%, κ = 0.4872)."),
            ("Hành động hiệu chỉnh: ", "5/8 ca lệch do cửa sổ snippet CSV cũ cắt 1.600 ký tự và 2/8 ca Judge v1 nới lỏng gán nhầm REF → đã siết thành Judge v2 chấm thống nhất toàn bộ 45 runs."),
        ],
        font_size=12.0, space_after=5.5, line_spacing=1.16, bullet_color=TEAL_ACCENT,
    )
    add_slide_number(slide, 15)


# ---------------------------------------------------------------------------
# Backup Slide 16 (B2): Sơ đồ CSDL (PostgreSQL + Neo4j + Qdrant)
# ---------------------------------------------------------------------------
def build_backup_b2_database_schema(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT_MIN, clear_placeholders=True)
    _add_backup_header(slide, "Backup B2 · Sơ đồ CSDL Đa tầng (Postgres, Neo4j, Qdrant)", "BACKUP · B2")

    # Left: PostgreSQL ER Diagram (1485x1431, ratio ~1.038)
    add_rect(slide, left=0.35, top=0.92, width=5.12, height=0.36, fill=HUST_RED, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=0.45, top=0.94, width=4.92, height=0.32,
        text="PostgreSQL 15 (6 bảng ORM + LangGraph Checkpoints)",
        font_size=11.6, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide, IMG_FIG / "d1_er.png",
        box_left=0.35, box_top=1.34, box_w=5.12, box_h=4.16,
        pad=0.06, frame_fill=WHITE, frame_border=BORDER_GRAY,
    )

    # Right: Neo4j Graph Schema (690x884, ratio ~0.781)
    add_rect(slide, left=5.65, top=0.92, width=4.00, height=0.36, fill=TEAL_ACCENT, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=5.75, top=0.94, width=3.80, height=0.32,
        text="Neo4j Knowledge Graph (MERGE + session_id)",
        font_size=11.6, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide, IMG_FIG / "d2_neo4j.png",
        box_left=5.65, box_top=1.34, box_w=4.00, box_h=4.16,
        pad=0.06, frame_fill=WHITE, frame_border=BORDER_GRAY,
    )

    # Bottom Strip: Qdrant + Isolation guarantees
    _add_takeaway_strip(
        slide,
        left=0.35,
        top=5.64,
        width=9.30,
        height=1.10,
        lead="Qdrant Vector DB (768d Cosine) & Cô lập dữ liệu: ",
        body="Lưu các chunk cấu trúc (P2) kèm payload {session_id, source_id, ref_id, section_type, priority}. Mọi truy vấn Qdrant bắt buộc lọc session_id; PostgreSQL bổ sung migration active_seconds (tạm dừng timeout HITL) và lưu lịch sử revision báo cáo.",
        accent=HUST_RED_DARK,
        fill=BG_CARD,
        font_size=11.8,
    )
    add_slide_number(slide, 16)


# ---------------------------------------------------------------------------
# Backup Slide 17 (B3): Chi tiết 10 mục bảo mật
# ---------------------------------------------------------------------------
def build_backup_b3_security_10(prs: Presentation) -> None:
    slide = add_slide(prs, LAYOUT_CONTENT_MIN, clear_placeholders=True)
    _add_backup_header(slide, "Backup B3 · Chi tiết 10 Hạng mục Kiểm toán Bảo mật", "BACKUP · B3")

    rows = [
        ("#", "Hạng mục Bảo mật", "Biện pháp Triển khai & Bằng chứng Kiểm chứng (10/10 PASS)"),
        ("01", "Quét bí mật toàn kho Git", "0 khóa API hay private key bị lộ (AIzaSy, sk-ant, tvly, PEM); .env nằm trong .gitignore."),
        ("02", "Không mật khẩu mặc định", "Cấu hình Pydantic đọc từ .env; Docker Production bắt buộc khai báo mật khẩu, không fallback yếu."),
        ("03", "Rate Limiting API", "Cửa sổ trượt 60 req/phút/IP trên /api/v1/* (429 + Retry-After); chống giả mạo X-Forwarded-For."),
        ("04", "HTTP Security Headers", "Gắn X-Content-Type-Options: nosniff, X-Frame-Options, Referrer-Policy ở cả FastAPI và Nginx."),
        ("05", "Chống SSRF (read_url)", "Chặn IP nội bộ, loopback, link-local, metadata cloud — kiểm tra lại trên từng hop redirect (≤ 5)."),
        ("06", "Upload PDF an toàn", "Kiểm magic bytes %PDF-, giới hạn ≤ 25 MB, lọc ký tự đường dẫn tên file, lưu ngoài web root."),
        ("07", "Chống Prompt Injection", "Cô lập dữ liệu Web/PDF bằng delimiter thụ động + Input/Domain Guardrail 2 tầng (P3)."),
        ("08", "Cô lập phiên (session_id)", "Lọc cứng session_id trên Qdrant, khóa ghép MERGE trên Neo4j và khóa ngoại trên PostgreSQL."),
        ("09", "Vệ sinh nhật ký (Log)", "0 dòng logger in api_key hay mật khẩu; chỉ ghi metadata cấu trúc (session_id, status, latency)."),
        ("10", "Phụ thuộc & Container", "npm audit --omit=dev = 0 lỗ hổng; Ruff quy tắc bảo mật Bandit S = 0; Backend chạy USER mowsis."),
    ]

    tbl_shape = slide.shapes.add_table(len(rows), 3, Inches(0.35), Inches(0.92), Inches(9.30), Inches(5.84))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(0.58)
    tbl.columns[1].width = Inches(2.42)
    tbl.columns[2].width = Inches(6.30)

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            if r_idx == 0:
                _style_cell(
                    cell, val, font_size=11.4, bold=True, color=WHITE, fill=HUST_RED,
                    align=PP_ALIGN.CENTER if c_idx == 0 else PP_ALIGN.LEFT, pad_y=0.03,
                )
            else:
                bg = BG_CARD if r_idx % 2 == 1 else WHITE
                if c_idx == 0:
                    _style_cell(cell, val, font_size=10.8, bold=True, color=TEAL_ACCENT, fill=TEAL_SOFT, align=PP_ALIGN.CENTER, pad_y=0.02)
                elif c_idx == 1:
                    _style_cell(cell, val, font_size=10.8, bold=True, color=INK_DARK, fill=bg, pad_y=0.02)
                else:
                    _style_cell(cell, val, font_size=10.8, bold=False, color=INK_DARK, fill=bg, pad_y=0.02)

    add_slide_number(slide, 17)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def build_all() -> Path:
    prs = load_cover_from_v1()
    build_slide_02_agenda(prs)
    build_slide_03_problem_goals(prs)
    build_slide_04_architecture(prs)
    build_slide_05_v1_to_v1_1(prs)
    build_slide_06_p2_chunking(prs)
    build_slide_07_p3_guardrail_hitl1(prs)
    build_slide_08_p4_hitl3_bilingual(prs)
    build_slide_09_ui_showcase(prs)
    build_slide_10_benchmark(prs)
    build_slide_11_ablation(prs)
    build_slide_12_quality_ops(prs)
    build_slide_13_conclusion(prs)
    build_slide_14_thank_you(prs)
    # 3 Backup Slides (15–17)
    build_backup_b1_judge_calibration(prs)
    build_backup_b2_database_schema(prs)
    build_backup_b3_security_10(prs)

    FINAL_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(FINAL_OUTPUT_PATH))
    print(f"Built {len(prs.slides)} slides -> {FINAL_OUTPUT_PATH}")
    return FINAL_OUTPUT_PATH


if __name__ == "__main__":
    build_all()
