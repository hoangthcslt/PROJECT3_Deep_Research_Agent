"""Part 1: Problem Statement, Related Systems, Actors & SRS (Slides 3-8).

Design rules aligned with user preference:
- Clean, high-contrast typography (body 12.5-15pt, headers 16-22pt).
- Minimal text, zero decorative clutter, scannable key takeaways.
"""
from __future__ import annotations

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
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
    lead_color: RGBColor = INK_DARK,
    body_color: RGBColor = INK_DARK,
    bullet_char: str = "• ",
) -> None:
    """Render concise bold-lead + body bullet list."""
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)

    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.18

        if bullet_char:
            rb = p.add_run()
            rb.text = bullet_char
            rb.font.name = FONT_MAIN
            rb.font.size = Pt(font_size)
            rb.font.bold = True
            rb.font.color.rgb = HUST_RED

        if lead:
            r1 = p.add_run()
            r1.text = lead
            r1.font.name = FONT_MAIN
            r1.font.size = Pt(font_size)
            r1.font.bold = True
            r1.font.color.rgb = lead_color

        if body:
            r2 = p.add_run()
            r2.text = body
            r2.font.name = FONT_MAIN
            r2.font.size = Pt(font_size)
            r2.font.bold = False
            r2.font.color.rgb = body_color


def _style_cell(
    cell,
    text: str,
    *,
    font_size: float = 12.0,
    bold: bool = False,
    color: RGBColor = INK_DARK,
    fill: RGBColor | None = None,
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.09)
    cell.margin_right = Inches(0.09)
    cell.margin_top = Inches(0.05)
    cell.margin_bottom = Inches(0.05)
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


def build_section_divider(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 3: Section 01 Divider using HUST Layout 1 (full red + dot circle)."""
    slide = add_slide(bundle.prs, LAYOUT_DIVIDER, clear_placeholders=True)

    add_pill_badge(
        slide,
        left=4.15,
        top=2.12,
        width=1.70,
        height=0.40,
        text="PHẦN 01",
        fill=HUST_GOLD,
        text_color=INK_DARK,
        font_size=13.0,
        bold=True,
    )
    add_textbox(
        slide,
        left=1.50,
        top=2.70,
        width=7.00,
        height=1.55,
        text="Bài toán, Hiện trạng\n& Yêu cầu Hệ thống",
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
        left=1.50,
        top=4.68,
        width=7.00,
        height=0.60,
        text="Phát biểu bài toán  ·  Khảo sát giải pháp  ·  Tác nhân  ·  Đặc tả SRS",
        font_size=14.5,
        color=WHITE,
        align=PP_ALIGN.CENTER,
    )
    add_slide_number(slide, slide_num, color=WHITE)


def build_problem_statement_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 4: Problem (Pain Points) -> Solution, 6-step cognitive loop, Input / Output / Constraints."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "1.1 Phát biểu Bài toán & Phạm vi Hệ thống")

    # Top row: Problem (Pain Points)  -->  MOWSIS Solution
    # Left box: Vấn đề đặt ra
    add_rect(
        slide,
        left=0.35,
        top=0.90,
        width=4.46,
        height=1.24,
        fill=HUST_GOLD_SOFT,
        border=HUST_GOLD,
        border_pt=1.0,
        rounded=True,
        corner_radius=0.07,
    )
    add_rect(slide, left=0.35, top=0.90, width=0.10, height=1.24, fill=HUST_GOLD)
    add_textbox(
        slide,
        left=0.54,
        top=0.96,
        width=4.18,
        height=0.28,
        text="VẤN ĐỀ ĐẶT RA",
        font_size=12.5,
        bold=True,
        color=HUST_RED_DARK,
    )
    _add_bullets(
        slide,
        left=0.54,
        top=1.24,
        width=4.20,
        height=0.88,
        items=[
            ("Khảo sát thủ công: ", "tốn 15–40 giờ, dễ sót bài mới."),
            ("LLM & công cụ đóng: ", "hay bịa nguồn, đắt, vận hành hộp đen."),
        ],
        font_size=11.8,
        space_after=4.0,
    )

    # Connector arrow between Problem -> Solution
    mid_arrow = slide.shapes.add_shape(
        MSO_SHAPE.RIGHT_ARROW, Inches(4.86), Inches(1.38), Inches(0.26), Inches(0.28)
    )
    mid_arrow.fill.solid()
    mid_arrow.fill.fore_color.rgb = HUST_RED
    mid_arrow.line.fill.background()

    # Right box: Giải pháp MOWSIS
    add_rect(
        slide,
        left=5.18,
        top=0.90,
        width=4.47,
        height=1.24,
        fill=HUST_RED_SOFT,
        border=HUST_RED,
        border_pt=1.0,
        rounded=True,
        corner_radius=0.07,
    )
    add_rect(slide, left=5.18, top=0.90, width=0.10, height=1.24, fill=HUST_RED)
    add_textbox(
        slide,
        left=5.37,
        top=0.96,
        width=4.20,
        height=0.28,
        text="GIẢI PHÁP MOWSIS",
        font_size=12.5,
        bold=True,
        color=HUST_RED_DARK,
    )
    _add_bullets(
        slide,
        left=5.37,
        top=1.24,
        width=4.22,
        height=0.88,
        items=[
            ("AI Agent tự chủ: ", "khảo sát & tổng hợp tài liệu khoa học CNTT."),
            ("Kiểm soát chặt: ", "\"No Citation, No Claim\" + 3 chốt HITL."),
        ],
        font_size=11.8,
        space_after=4.0,
    )

    # 6-step closed cognitive loop chevron strip
    add_textbox(
        slide,
        left=0.35,
        top=2.24,
        width=9.30,
        height=0.28,
        text="Chuỗi nhận thức khép kín (6 bước)",
        font_size=13.0,
        bold=True,
        color=HUST_RED_DARK,
    )
    steps = [
        ("1. Phân rã", "3–5 câu hỏi phụ"),
        ("2. Tìm kiếm", "Scholar + Tavily"),
        ("3. Đọc sâu", "PDF đa cột & Web"),
        ("4. Bóc tách", "Claim & Metric"),
        ("5. Phản tư", "Lấp lỗ hổng"),
        ("6. Tổng hợp", "Báo cáo [^REF_X]"),
    ]
    box_w = 1.44
    gap = 0.13
    start_x = 0.35
    for idx, (s_title, s_sub) in enumerate(steps):
        x = start_x + idx * (box_w + gap)
        is_last = idx == len(steps) - 1
        bg = HUST_RED if is_last else BG_CARD
        bdr = HUST_RED if is_last else BORDER_GRAY
        t_col = WHITE if is_last else HUST_RED_DARK
        sub_col = WHITE if is_last else INK_MUTED

        add_rect(
            slide, left=x, top=2.56, width=box_w, height=0.86,
            fill=bg, border=bdr, border_pt=1.0, rounded=True, corner_radius=0.12,
        )
        add_textbox(
            slide, left=x + 0.05, top=2.63, width=box_w - 0.10, height=0.32,
            text=s_title, font_size=12.5, bold=True, color=t_col, align=PP_ALIGN.CENTER,
        )
        add_textbox(
            slide, left=x + 0.05, top=2.97, width=box_w - 0.10, height=0.34,
            text=s_sub, font_size=11.0, color=sub_col, align=PP_ALIGN.CENTER,
        )
        if not is_last:
            arrow = slide.shapes.add_shape(
                MSO_SHAPE.RIGHT_ARROW, Inches(x + box_w + 0.015), Inches(2.90), Inches(0.10), Inches(0.18)
            )
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = HUST_GOLD
            arrow.line.fill.background()

    # 3 Bottom Cards: Input | Output | Guardrails & Budget
    cards = [
        (
            "ĐẦU VÀO",
            HUST_RED,
            [
                ("Đề tài CNTT: ", "Câu hỏi / từ khóa"),
                ("Độ sâu: ", "Quick (1), Standard (2), Deep (3)"),
                ("Bộ lọc: ", "Khoảng năm xuất bản"),
                ("PDF nền tảng: ", "Tùy chọn tải lên"),
            ],
        ),
        (
            "ĐẦU RA (4 SẢN PHẨM)",
            HUST_GOLD,
            [
                ("Kế hoạch: ", "3–5 câu hỏi phụ"),
                ("Báo cáo: ", "Markdown 5 phần + [^REF_X]"),
                ("Trích dẫn: ", "BibTeX (references.bib)"),
                ("Đồ thị tri thức: ", "Neo4j (Concept–Finding)"),
            ],
        ),
        (
            "GIỚI HẠN & NGÂN SÁCH",
            TEAL_ACCENT,
            [
                ("Chống bịa đặt: ", "No Citation, No Claim"),
                ("Trần token: ", "≤ 150.000 token / phiên"),
                ("Giới hạn lặp: ", "Tối đa 3 vòng phản tư"),
                ("Mục tiêu: ", "3–5 phút · ≤ $0.10 / phiên"),
            ],
        ),
    ]
    col_w = 2.98
    col_gap = 0.18
    for idx, (c_title, accent, items) in enumerate(cards):
        x = 0.35 + idx * (col_w + col_gap)
        add_rect(
            slide, left=x, top=3.60, width=col_w, height=3.12,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=1.0, rounded=True, corner_radius=0.06,
        )
        add_rect(slide, left=x, top=3.60, width=col_w, height=0.42, fill=accent)
        add_textbox(
            slide, left=x + 0.12, top=3.62, width=col_w - 0.24, height=0.38,
            text=c_title, font_size=13.5, bold=True, color=WHITE, valign=MSO_ANCHOR.MIDDLE,
        )
        _add_bullets(
            slide, left=x + 0.14, top=4.14, width=col_w - 0.26, height=2.50,
            items=items, font_size=12.5, space_after=7.5,
        )

    add_slide_number(slide, slide_num)


def build_survey_comparison_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 5: Related Systems Survey & Comparison Matrix."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "1.2 Khảo sát Hiện trạng & So sánh Giải pháp")

    # Top compact 4-card strip of surveyed systems
    systems = [
        ("OpenAI Deep Research", "Đắt ($200/tháng khi ra mắt); vận hành hộp đen, không HITL/KG"),
        ("Perplexity Pro", "Tìm web nhanh; yếu phân tích sâu DOI & bảng PDF, không tự host"),
        ("Gemini Deep Research", "Ngữ cảnh lớn; thiên về web tổng quát, chưa tối ưu hội nghị CNTT"),
        ("Stanford STORM", "Mã nguồn mở dạng CLI; thiếu Web UI, HITL & quản trị ngân sách"),
    ]
    sw = 2.24
    sgap = 0.11
    for idx, (name, gap_txt) in enumerate(systems):
        x = 0.35 + idx * (sw + sgap)
        add_rect(
            slide, left=x, top=0.92, width=sw, height=1.24,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=0.9, rounded=True, corner_radius=0.08,
        )
        add_rect(slide, left=x, top=0.92, width=sw, height=0.07, fill=HUST_RED)
        add_textbox(
            slide, left=x + 0.10, top=1.04, width=sw - 0.20, height=0.30,
            text=name, font_size=12.0, bold=True, color=HUST_RED_DARK,
        )
        add_textbox(
            slide, left=x + 0.10, top=1.36, width=sw - 0.20, height=0.76,
            text=gap_txt, font_size=11.0, color=INK_MUTED, line_spacing=1.15,
        )

    # Clean high-readability comparison table (7 rows x 4 cols)
    rows_data = [
        ("Tiêu chí", "Thủ công (Zotero/Scholar)", "OpenAI / STORM", "MOWSIS (Mục tiêu)"),
        ("Thời gian & Chi phí", "15–40 giờ · Tốn công", "Đắt (OpenAI) / tùy LLM", "3–5 phút · ≤ $0.10 / phiên"),
        ("Tương tác HITL", "Thủ công toàn bộ", "Hộp đen / rất hạn chế", "3 chốt duyệt: Plan, Nguồn, Báo cáo"),
        ("Nguồn học thuật", "Người dùng tự tìm", "Web tổng quát", "Semantic Scholar + Tavily + PDF"),
        ("Biểu diễn tri thức", "Ghi chép rời rạc", "Văn bản thô", "Báo cáo chuẩn + Đồ thị Neo4j"),
        ("Bảo mật dữ liệu", "Cục bộ hoàn toàn", "Cloud bên ngoài", "PDF & Vector cục bộ (Docker)*"),
        ("Chống ảo giác", "Tự kiểm chứng", "Trung bình", "No Citation, No Claim + Guardrail"),
    ]

    table_shape = slide.shapes.add_table(
        len(rows_data), 4, Inches(0.35), Inches(2.34), Inches(9.30), Inches(4.15)
    )
    tbl = table_shape.table
    tbl.columns[0].width = Inches(1.85)
    tbl.columns[1].width = Inches(2.15)
    tbl.columns[2].width = Inches(2.25)
    tbl.columns[3].width = Inches(3.05)

    for r_idx, row in enumerate(rows_data):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            if r_idx == 0:
                bg = HUST_RED_DARK if c_idx == 3 else HUST_RED
                _style_cell(cell, val, font_size=12.0, bold=True, color=WHITE, fill=bg)
            else:
                if c_idx == 3:
                    bg = HUST_RED_SOFT
                    _style_cell(cell, val, font_size=12.0, bold=True, color=HUST_RED_DARK, fill=bg)
                elif c_idx == 0:
                    bg = BG_CARD if r_idx % 2 == 1 else WHITE
                    _style_cell(cell, val, font_size=12.0, bold=True, color=INK_DARK, fill=bg)
                else:
                    bg = BG_CARD if r_idx % 2 == 1 else WHITE
                    _style_cell(cell, val, font_size=11.8, bold=False, color=INK_MUTED, fill=bg)

    add_textbox(
        slide,
        left=0.35,
        top=6.56,
        width=9.30,
        height=0.28,
        text="*Lưu ý: Nội dung văn bản vẫn gửi qua API LLM khi xử lý. Giá trị cột MOWSIS là mục tiêu thiết kế (kết quả đo thực tế ở Phần 04).",
        font_size=10.5,
        italic=True,
        color=INK_LIGHT,
    )
    add_slide_number(slide, slide_num)


def build_actors_personas_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 6: Target Personas & System Actors."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "1.3 Người dùng Mục tiêu & Tác nhân Hệ thống")

    # LEFT COLUMN: 3 Target Personas
    add_textbox(
        slide, left=0.35, top=0.92, width=4.35, height=0.34,
        text="Người dùng mục tiêu (Target Personas)",
        font_size=15.0, bold=True, color=HUST_RED_DARK,
    )

    personas = [
        (
            "01",
            "Sinh viên Đồ án / Khóa luận",
            "Viết tổng quan tài liệu (Literature Review), tìm bài báo nền tảng và xuất BibTeX chuẩn.",
            HUST_RED,
        ),
        (
            "02",
            "Giảng viên & Nghiên cứu sinh",
            "Phát hiện khoảng trống nghiên cứu (Research Gap), đối soát tính mới bản thảo PDF với SOTA.",
            HUST_GOLD,
        ),
        (
            "03",
            "Chuyên viên Phân tích Công nghệ",
            "So sánh giải pháp kỹ thuật dựa trên số liệu benchmark định lượng, có nguồn kiểm chứng.",
            TEAL_ACCENT,
        ),
    ]
    for idx, (num, title, desc, color) in enumerate(personas):
        y = 1.38 + idx * 1.76
        add_rect(
            slide, left=0.35, top=y, width=4.35, height=1.56,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=1.0, rounded=True, corner_radius=0.08,
        )
        add_rect(slide, left=0.35, top=y, width=0.10, height=1.56, fill=color)
        add_pill_badge(
            slide, left=0.58, top=y + 0.16, width=0.54, height=0.32,
            text=num, fill=color, text_color=WHITE, font_size=12.0,
        )
        add_textbox(
            slide, left=1.22, top=y + 0.14, width=3.36, height=0.36,
            text=title, font_size=14.0, bold=True, color=INK_DARK, valign=MSO_ANCHOR.MIDDLE,
        )
        add_textbox(
            slide, left=0.58, top=y + 0.62, width=3.98, height=0.84,
            text=desc, font_size=12.5, color=INK_MUTED, line_spacing=1.22,
        )

    # RIGHT COLUMN: 4 Actor Groups
    add_textbox(
        slide, left=4.95, top=0.92, width=4.70, height=0.34,
        text="Danh mục Tác nhân Hệ thống",
        font_size=15.0, bold=True, color=HUST_RED_DARK,
    )

    actor_groups = [
        (
            "Tác nhân Con người",
            HUST_RED_SOFT,
            HUST_RED_DARK,
            [
                ("Researcher (Chính): ", "Nhập đề tài, duyệt 3 chốt HITL, đọc & xuất báo cáo"),
                ("Quản trị viên (Phụ): ", "Cấu hình khóa API, ngân sách, Docker qua .env"),
            ],
        ),
        (
            "Tác nhân Nội bộ (LangGraph)",
            BG_CARD,
            INK_DARK,
            [
                ("7 Node xử lý + Guardrails: ", "Planner, Searcher, Reader, Extractor, KG Builder, Reflector, Synthesizer"),
            ],
        ),
        (
            "Dịch vụ API Bên ngoài",
            HUST_GOLD_SOFT,
            HUST_RED_DARK,
            [
                ("LLM & Embedding: ", "Gemini API (suy luận & vector hóa)"),
                ("Tìm kiếm: ", "Semantic Scholar (DOI/Citation), Tavily Web"),
                ("Xác thực (Mở rộng): ", "Google OAuth2 (UC-10)"),
            ],
        ),
        (
            "Hệ thống Lưu trữ (4 tầng)",
            TEAL_SOFT,
            TEAL_ACCENT,
            [
                ("PostgreSQL · Qdrant · Neo4j · Local Storage: ", "Phiên & checkpoint, vector chunk, đồ thị tri thức, PDF tải lên"),
            ],
        ),
    ]

    gy = 1.38
    heights = [1.44, 1.00, 1.48, 1.04]
    for (g_title, g_fill, g_col, items), h in zip(actor_groups, heights):
        add_rect(
            slide, left=4.95, top=gy, width=4.70, height=h,
            fill=g_fill, border=BORDER_GRAY, border_pt=0.9, rounded=True, corner_radius=0.08,
        )
        add_textbox(
            slide, left=5.12, top=gy + 0.08, width=4.36, height=0.28,
            text=g_title, font_size=13.0, bold=True, color=g_col,
        )
        _add_bullets(
            slide, left=5.12, top=gy + 0.37, width=4.40, height=h - 0.40,
            items=items, font_size=11.8, space_after=3.5,
        )
        gy += h + 0.13

    add_slide_number(slide, slide_num)


def build_functional_req_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 7: Functional Requirements — Core MVP (F01-F06) vs Extended Scope (FE-01..05)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "1.4 Đặc tả Yêu cầu Chức năng (Core MVP & Mở rộng)")

    # LEFT: Core MVP (F01 - F06)
    add_rect(slide, left=0.35, top=0.92, width=4.68, height=0.42, fill=HUST_RED, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=0.50, top=0.94, width=4.40, height=0.38,
        text="ĐƯỜNG GĂNG CỐT LÕI — CORE MVP (F01–F06)",
        font_size=12.5, bold=True, color=WHITE, valign=MSO_ANCHOR.MIDDLE,
    )

    core_reqs = [
        ("F01", "Khởi tạo chủ đề", "Đề tài CNTT, độ sâu (Quick/Std/Deep), năm, tải PDF"),
        ("F02", "Lập & duyệt kế hoạch", "Sinh 3–5 câu hỏi phụ; dừng HITL 1 để sửa/duyệt"),
        ("F03", "Tìm kiếm & đọc sâu", "Semantic Scholar, Tavily; đọc PDF đa cột (PyMuPDF)"),
        ("F04", "Trích xuất tri thức", "Bóc tách Claim/Evidence/Metric; lưu vector Qdrant"),
        ("F05", "Đánh giá & phản tư", "Reflector chấm Coverage; tìm bổ sung ≤ 3 vòng"),
        ("F06", "Tổng hợp báo cáo", "Viết 5 phần + Citation Guardrail; xuất Markdown"),
    ]
    for idx, (code, title, desc) in enumerate(core_reqs):
        y = 1.46 + idx * 0.88
        add_rect(
            slide, left=0.35, top=y, width=4.68, height=0.78,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.10,
        )
        add_pill_badge(
            slide, left=0.46, top=y + 0.18, width=0.66, height=0.40,
            text=code, fill=HUST_RED_SOFT, text_color=HUST_RED_DARK, font_size=12.0,
        )
        add_textbox(
            slide, left=1.22, top=y + 0.08, width=3.70, height=0.28,
            text=title, font_size=13.0, bold=True, color=INK_DARK,
        )
        add_textbox(
            slide, left=1.22, top=y + 0.37, width=3.72, height=0.36,
            text=desc, font_size=11.5, color=INK_MUTED,
        )

    # RIGHT: Extended Scope (FE-01 - FE-05)
    add_rect(slide, left=5.22, top=0.92, width=4.43, height=0.42, fill=HUST_GOLD, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=5.36, top=0.94, width=4.15, height=0.38,
        text="TÍNH NĂNG MỞ RỘNG (FE-01 – FE-05)",
        font_size=12.5, bold=True, color=INK_DARK, valign=MSO_ANCHOR.MIDDLE,
    )

    ext_reqs = [
        ("FE-01", "Đồ thị tri thức Neo4j", "Pluggable (ENABLE_NEO4J), tắt không gián đoạn lõi", "v1.0", TEAL_SOFT, TEAL_ACCENT),
        ("FE-02", "Tuyển chọn nguồn (HITL 2)", "Phân hạng uy tín Tier 1/2/3 để tick chọn trước khi đọc", "v1.0", TEAL_SOFT, TEAL_ACCENT),
        ("FE-03", "Xuất bản đa định dạng", "Xuất báo cáo PDF in ấn & tệp references.bib (LaTeX)", "v1.0", TEAL_SOFT, TEAL_ACCENT),
        ("FE-05", "Review & Viết lại (HITL 3)", "Duyệt, hủy hoặc góp ý viết lại (tối đa 2 lần)", "v1.0", TEAL_SOFT, TEAL_ACCENT),
        ("FE-04", "Cá nhân hóa Google OAuth2", "Hồ sơ sở thích theo tài khoản & lọc mềm (soft penalty)", "Mở rộng*", HUST_GOLD_SOFT, HUST_RED_DARK),
    ]
    for idx, (code, title, desc, status, st_bg, st_col) in enumerate(ext_reqs):
        y = 1.46 + idx * 1.00
        add_rect(
            slide, left=5.22, top=y, width=4.43, height=0.90,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.10,
        )
        add_pill_badge(
            slide, left=5.33, top=y + 0.14, width=0.72, height=0.30,
            text=code, fill=HUST_GOLD_SOFT, text_color=HUST_RED_DARK, font_size=11.0,
        )
        add_pill_badge(
            slide, left=8.72, top=y + 0.14, width=0.82, height=0.28,
            text=status, fill=st_bg, text_color=st_col, font_size=10.0,
        )
        add_textbox(
            slide, left=6.14, top=y + 0.12, width=2.55, height=0.32,
            text=title, font_size=12.8, bold=True, color=INK_DARK,
        )
        add_textbox(
            slide, left=5.33, top=y + 0.48, width=4.22, height=0.36,
            text=desc, font_size=11.5, color=INK_MUTED,
        )

    add_textbox(
        slide,
        left=5.22,
        top=6.46,
        width=4.43,
        height=0.30,
        text="*FE-04 (Google OAuth2 UI): đã thiết kế bảng sở thích nền, tạm hoãn UI ở mốc v1.0.",
        font_size=10.0,
        italic=True,
        color=INK_LIGHT,
    )
    add_slide_number(slide, slide_num)


def build_nfr_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 8: Non-Functional Requirements (NFR-01..06) as 2x3 high-impact KPI cards."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "1.5 Yêu cầu Phi chức năng (Chỉ tiêu Thiết kế SRS)")

    nfrs = [
        (
            "NFR-01 · TÍNH TRUNG THỰC",
            "≥ 95%  |  100%",
            "Faithfulness ≥ 95%; tỷ lệ trích dẫn hợp lệ 100% qua Citation Guardrail.",
            HUST_RED,
        ),
        (
            "NFR-02 · HIỆU NĂNG",
            "≤ 2s  |  3–5 phút",
            "TTFT qua WebSocket ≤ 2 giây; phiên Standard hoàn tất trong 3–5 phút.",
            HUST_RED,
        ),
        (
            "NFR-03 · NGÂN SÁCH & CHI PHÍ",
            "≤ 150k  |  ≤ $0.10",
            "Trần 150.000 token & ≤ $0.10/phiên; tối đa 3 vòng lặp và 2 lần viết lại.",
            HUST_GOLD,
        ),
        (
            "NFR-04 · KHẢ NĂNG BẢO TRÌ",
            "Clean Architecture",
            "Đầy đủ Type Hint; model LLM/Embedding cấu hình động qua .env, dễ thay thế.",
            HUST_GOLD,
        ),
        (
            "NFR-05 · BẢO MẬT & RIÊNG TƯ",
            "Local Docker + .env",
            "PDF & CSDL lưu cục bộ qua Docker; khóa API quản lý riêng qua .env.*",
            TEAL_ACCENT,
        ),
        (
            "NFR-06 · TRẢI NGHIỆM (UX)",
            "Real-time Streaming",
            "Giao diện Dark UI hiện đại, trực quan hóa luồng suy nghĩ AI theo thời gian thực.",
            TEAL_ACCENT,
        ),
    ]

    cw = 2.98
    ch = 2.52
    gx = 0.18
    gy = 0.22
    for idx, (label, metric, desc, accent) in enumerate(nfrs):
        r, c = divmod(idx, 3)
        x = 0.35 + c * (cw + gx)
        y = 0.96 + r * (ch + gy)

        add_rect(
            slide, left=x, top=y, width=cw, height=ch,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=1.0, rounded=True, corner_radius=0.07,
        )
        add_rect(slide, left=x, top=y, width=cw, height=0.10, fill=accent)

        add_textbox(
            slide, left=x + 0.16, top=y + 0.24, width=cw - 0.32, height=0.32,
            text=label, font_size=11.5, bold=True, color=INK_MUTED,
        )
        add_textbox(
            slide, left=x + 0.16, top=y + 0.64, width=cw - 0.32, height=0.58,
            text=metric, font_size=19.5, bold=True, color=accent, valign=MSO_ANCHOR.MIDDLE,
        )
        add_rect(slide, left=x + 0.16, top=y + 1.32, width=0.90, height=0.04, fill=BORDER_GRAY)
        add_textbox(
            slide, left=x + 0.16, top=y + 1.46, width=cw - 0.32, height=0.92,
            text=desc, font_size=12.5, color=INK_DARK, line_spacing=1.24,
        )

    add_textbox(
        slide,
        left=0.35,
        top=6.42,
        width=9.30,
        height=0.28,
        text="*Chỉ tiêu thiết kế (mục tiêu SRS); nội dung gửi qua API Gemini khi suy luận. Kết quả đo thực tế trình bày ở Phần 04.",
        font_size=10.5,
        italic=True,
        color=INK_LIGHT,
    )
    add_slide_number(slide, slide_num)


def build_part(bundle: TemplateBundle, start_slide_num: int = 3) -> int:
    """Build all 6 slides of Part 1 and return next slide number."""
    n = start_slide_num
    build_section_divider(bundle, n); n += 1
    build_problem_statement_slide(bundle, n); n += 1
    build_survey_comparison_slide(bundle, n); n += 1
    build_actors_personas_slide(bundle, n); n += 1
    build_functional_req_slide(bundle, n); n += 1
    build_nfr_slide(bundle, n); n += 1
    return n
