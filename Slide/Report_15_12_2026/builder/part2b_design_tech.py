"""Part 2b: System Design & Technology Decisions (Slides 14-19).

Uses rendered high-resolution PlantUML diagrams from `figures/d1..d5.png`.
Cross-checked against actual v1.0 implementation (`docs/spec/03_changes_from_old_report.md`).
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
    title_size: float = 13.0,
    body_size: float = 12.0,
) -> None:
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
        left=left + 0.17,
        top=top + 0.08,
        width=width - 0.25,
        height=0.30,
        text=title,
        font_size=title_size,
        bold=True,
        color=HUST_RED_DARK if accent != TEAL_ACCENT else TEAL_ACCENT,
    )
    add_textbox(
        slide,
        left=left + 0.17,
        top=top + 0.39,
        width=width - 0.25,
        height=height - 0.45,
        text=body,
        font_size=body_size,
        color=INK_DARK,
        line_spacing=1.18,
    )


def _style_cell(
    cell,
    text: str,
    *,
    font_size: float = 11.2,
    bold: bool = False,
    color: RGBColor = INK_DARK,
    fill: RGBColor | None = None,
    font_name: str = FONT_MAIN,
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
    p.line_spacing = 1.10
    run = p.add_run()
    run.text = text
    run.font.name = font_name
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color


def build_component_arch_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 14: Architectural Styles & Component Diagram (d3_component.png)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "2.5 Phong cách Kiến trúc & Sơ đồ Thành phần")

    # Left: Component diagram (aspect ~1.30)
    _add_fitted_picture(
        slide,
        FIGURES_DIR / "d3_component.png",
        box_left=0.35,
        box_top=0.92,
        box_w=5.55,
        box_h=5.20,
    )

    # Right: 3 Architectural Pillars
    add_textbox(
        slide, left=6.08, top=0.92, width=3.57, height=0.32,
        text="3 Phong cách Kiến trúc kết hợp",
        font_size=14.0, bold=True, color=HUST_RED_DARK,
    )
    pillars = [
        (
            "1. Modular Monolith (FastAPI)",
            "Tách rõ tầng api/, graph/, tools/, services/, guardrails/ — dễ bảo trì, triển khai gọn.",
            HUST_RED,
            BG_CARD,
        ),
        (
            "2. State Machine (LangGraph)",
            "Đồ thị có chu kỳ, lưu checkpoint bền vững qua AsyncPostgresSaver cho 3 chốt HITL.",
            HUST_GOLD,
            HUST_GOLD_SOFT,
        ),
        (
            "3. Event-Driven WebSocket v1",
            "Stream tiến trình suy luận thời gian thực về React, hỗ trợ replay khi mất kết nối.",
            TEAL_ACCENT,
            TEAL_SOFT,
        ),
    ]
    y = 1.32
    for title, body, accent, fill in pillars:
        _add_info_card(
            slide, left=6.08, top=y, width=3.57, height=1.50,
            title=title, body=body, accent=accent, fill=fill,
            title_size=12.8, body_size=11.8,
        )
        y += 1.64

    # Bottom layer summary strip
    add_rect(
        slide, left=0.35, top=6.26, width=9.30, height=0.48,
        fill=HUST_RED_SOFT, border=BORDER_GRAY, border_pt=0.8, rounded=True, corner_radius=0.14,
    )
    add_textbox(
        slide, left=0.48, top=6.30, width=9.05, height=0.40,
        text="4 tầng tách biệt: Giao diện React 19  →  Điều hành FastAPI & Guardrails  →  LangGraph 10 Node  →  Lưu trữ 3 CSDL.",
        font_size=12.0, bold=True, color=HUST_RED_DARK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_slide_number(slide, slide_num)


def build_deployment_arch_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 15: Docker Compose Deployment Architecture (d4_deploy.png)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "2.6 Kiến trúc Triển khai (Docker Compose Production)")

    # Left: Deployment diagram (aspect ~1.45)
    _add_fitted_picture(
        slide,
        FIGURES_DIR / "d4_deploy.png",
        box_left=0.35,
        box_top=0.92,
        box_w=5.95,
        box_h=5.20,
    )

    # Right: 3 runtime tiers
    add_textbox(
        slide, left=6.48, top=0.92, width=3.17, height=0.32,
        text="Cấu trúc 5 Container",
        font_size=14.0, bold=True, color=HUST_RED_DARK,
    )
    tiers = [
        (
            "Frontend (Nginx :3000)",
            "Build tĩnh React 19 (15.3 MB), reverse proxy /api & /ws, bổ sung security headers.",
            HUST_RED,
            BG_CARD,
        ),
        (
            "Backend (FastAPI :8000)",
            "Chạy user non-root (uid=1000), tự chạy Alembic migration lúc khởi động.",
            HUST_GOLD,
            HUST_GOLD_SOFT,
        ),
        (
            "Data & Dịch vụ ngoài",
            "PostgreSQL 15, Qdrant, Neo4j chạy cục bộ; gọi HTTPS tới Gemini, Scholar & Tavily.",
            TEAL_ACCENT,
            TEAL_SOFT,
        ),
    ]
    y = 1.32
    for title, body, accent, fill in tiers:
        _add_info_card(
            slide, left=6.48, top=y, width=3.17, height=1.50,
            title=title, body=body, accent=accent, fill=fill,
            title_size=12.8, body_size=11.8,
        )
        y += 1.64

    add_rect(
        slide, left=0.35, top=6.26, width=9.30, height=0.48,
        fill=TEAL_SOFT, border=BORDER_GRAY, border_pt=0.8, rounded=True, corner_radius=0.14,
    )
    add_textbox(
        slide, left=0.48, top=6.30, width=9.05, height=0.40,
        text="Triển khai trọn bộ 1 lệnh qua docker-compose.prod.yml — đã kiểm chứng thực tế 5/5 container healthy (Phần 05).",
        font_size=12.0, bold=True, color=TEAL_ACCENT, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_slide_number(slide, slide_num)


def build_langgraph_design_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 16: LangGraph 10-Node State Graph (d5_langgraph.png) + 7 Processing Nodes Table."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "2.7 Thiết kế Luồng LangGraph (7 Node xử lý + 3 HITL)")

    # Left: tall narrow LangGraph diagram (aspect = 0.44 -> 2.65 x 5.82 fits perfectly)
    _add_fitted_picture(
        slide,
        FIGURES_DIR / "d5_langgraph.png",
        box_left=0.35,
        box_top=0.92,
        box_w=2.75,
        box_h=5.82,
    )

    # Right top: compact 7-node responsibility table
    rows = [
        ("Node", "Đầu vào → Đầu ra chính", "Công cụ / Dịch vụ"),
        ("Planner", "Query, năm, preview PDF → 3–5 câu hỏi phụ", "Gemini (JSON Schema)"),
        ("Searcher", "Kế hoạch đã duyệt → 10–15 nguồn (Tier, DOI)", "Semantic Scholar, Tavily"),
        ("Reader", "Nguồn đã chọn + PDF → Văn bản Markdown", "pymupdf4llm, read_url"),
        ("Extractor", "Chunk Qdrant → Findings <Claim, Evidence>", "Gemini, Embedding 768d"),
        ("KG Builder", "Findings, metadata → Nút & cạnh đồ thị", "Neo4j (pluggable)"),
        ("Reflector", "Kế hoạch, Findings → Coverage & gap query", "Gemini (ngưỡng 0.75)"),
        ("Synthesizer", "Ngữ cảnh Qdrant → Báo cáo 5 phần [^REF_X]", "Gemini, Citation Guard"),
    ]
    tbl_shape = slide.shapes.add_table(len(rows), 3, Inches(3.26), Inches(0.92), Inches(6.39), Inches(4.32))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(1.18)
    tbl.columns[1].width = Inches(3.38)
    tbl.columns[2].width = Inches(1.83)

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            if r_idx == 0:
                _style_cell(cell, val, font_size=11.5, bold=True, color=WHITE, fill=HUST_RED)
            else:
                bg = BG_CARD if r_idx % 2 == 1 else WHITE
                is_node = c_idx == 0
                _style_cell(
                    cell,
                    val,
                    font_size=11.0,
                    bold=is_node,
                    color=HUST_RED_DARK if is_node else INK_DARK,
                    fill=bg,
                )

    # Right bottom: HITL Rule 2 & Shared State callout
    add_rect(
        slide, left=3.26, top=5.38, width=6.39, height=1.36,
        fill=HUST_RED_SOFT, border=HUST_RED, border_pt=0.95, rounded=True, corner_radius=0.07,
    )
    add_rect(slide, left=3.26, top=5.38, width=0.09, height=1.36, fill=HUST_RED)
    add_textbox(
        slide, left=3.44, top=5.46, width=6.10, height=0.28,
        text="Nguyên tắc thiết kế HITL & Trạng thái dùng chung (DeepResearchState)",
        font_size=12.5, bold=True, color=HUST_RED_DARK,
    )
    add_textbox(
        slide,
        left=3.44,
        top=5.76,
        width=6.10,
        height=0.92,
        text=(
            "• 3 chốt HITL là 3 node độc lập (plan_approval, source_curation, report_review) — không gọi LLM trước interrupt() để tránh chạy lặp khi resume.\n"
            "• DeepResearchState chia sẻ xuyên suốt: plan, sources, findings, coverage_score, loop_count, rewrite_count, tokens_used."
        ),
        font_size=11.3,
        color=INK_DARK,
        line_spacing=1.18,
    )
    add_slide_number(slide, slide_num)


def build_database_design_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 17: Multi-Store Persistence — PostgreSQL (d1_er) + Qdrant + Neo4j (d2_neo4j)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "2.8 Thiết kế Cơ sở Dữ liệu Đa tầng (Polyglot Persistence)")

    # LEFT: PostgreSQL ER diagram + key tables
    add_rect(slide, left=0.35, top=0.90, width=4.68, height=0.36, fill=HUST_RED, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=0.45, top=0.91, width=4.48, height=0.34,
        text="PostgreSQL 15 — Phiên, Checkpoint & Báo cáo",
        font_size=12.2, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide,
        FIGURES_DIR / "d1_er.png",
        box_left=0.35,
        box_top=1.32,
        box_w=4.68,
        box_h=4.38,
    )
    add_rect(
        slide, left=0.35, top=5.78, width=4.68, height=0.96,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.08,
    )
    add_textbox(
        slide, left=0.47, top=5.86, width=4.46, height=0.82,
        text=(
            "• Lõi: research_sessions, sources, final_reports, checkpoints.\n"
            "• Mở rộng: sources & source_feedback cho HITL 2, học sở thích."
        ),
        font_size=11.0, color=INK_DARK, line_spacing=1.22,
    )

    # RIGHT TOP: Qdrant Vector Store
    add_rect(slide, left=5.20, top=0.90, width=4.45, height=0.36, fill=HUST_GOLD, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=5.30, top=0.91, width=4.25, height=0.34,
        text="Qdrant — Vector Knowledge Base (RAG)",
        font_size=12.2, bold=True, color=INK_DARK, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(
        slide, left=5.20, top=1.32, width=4.45, height=1.56,
        fill=HUST_GOLD_SOFT, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.07,
    )
    add_textbox(
        slide, left=5.34, top=1.40, width=4.20, height=1.42,
        text=(
            "• Collection: research_knowledge_base\n"
            "• Vector cố định 768 chiều (Cosine) — gemini-embedding-001.\n"
            "• Cô lập phiên: mọi truy vấn bắt buộc lọc theo session_id.\n"
            "• Payload: source_id, source_type, chunk_id, title, url, text."
        ),
        font_size=11.4, color=INK_DARK, line_spacing=1.20,
    )

    # RIGHT BOTTOM: Neo4j Knowledge Graph (d2_neo4j.png + concise ontology)
    add_rect(slide, left=5.20, top=3.02, width=4.45, height=0.36, fill=TEAL_ACCENT, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=5.30, top=3.03, width=4.25, height=0.34,
        text="Neo4j — Đồ thị Tri thức (Pluggable)",
        font_size=12.2, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide,
        FIGURES_DIR / "d2_neo4j.png",
        box_left=5.20,
        box_top=3.44,
        box_w=2.12,
        box_h=3.30,
    )
    add_rect(
        slide, left=7.42, top=3.44, width=2.23, height=3.30,
        fill=TEAL_SOFT, border=BORDER_GRAY, border_pt=0.85, rounded=True, corner_radius=0.07,
    )
    add_textbox(
        slide, left=7.52, top=3.54, width=2.04, height=3.12,
        text=(
            "4 loại nút:\n"
            "Concept, Source,\n"
            "Author, Finding.\n\n"
            "6 quan hệ:\n"
            "AUTHORED, CITES,\n"
            "DISCUSSES, SUPPORTS,\n"
            "CONTRADICTS...\n\n"
            "Ghi MERGE gắn\n"
            "session_id an toàn."
        ),
        font_size=11.0, color=INK_DARK, line_spacing=1.14,
    )

    add_slide_number(slide, slide_num)


def build_api_guardrails_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 18: REST/WebSocket API Groups & 4-Layer Guardrails + Budget Gate."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "2.9 Giao diện API, Guardrails & Quản trị Ngân sách")

    # LEFT: API Endpoints grouped cleanly into 3 cards
    add_textbox(
        slide, left=0.35, top=0.92, width=4.60, height=0.32,
        text="Giao diện REST (/api/v1) & WebSocket",
        font_size=14.5, bold=True, color=HUST_RED_DARK,
    )

    api_groups = [
        (
            "1. Khởi tạo & Điều phối 3 chốt HITL",
            HUST_RED,
            BG_CARD,
            [
                ("POST /research/start", "Tạo phiên & cấu hình"),
                ("POST /research/upload-pdf", "Tải PDF (≤ 25 MB)"),
                ("POST /research/{id}/resume", "Duyệt / sửa / viết lại"),
                ("POST /research/{id}/cancel", "Hủy phiên tức thì"),
            ],
        ),
        (
            "2. Streaming, Báo cáo & Đồ thị Tri thức",
            HUST_GOLD,
            BG_CARD,
            [
                ("WS   /ws/{session_id}", "Stream sự kiện & replay"),
                ("GET  /research/{id}/report", "Lấy báo cáo & trích dẫn"),
                ("GET  /research/{id}/export", "Xuất .md / .pdf / .bib"),
                ("GET  /research/{id}/graph", "Truy vấn đồ thị Neo4j"),
            ],
        ),
        (
            "3. Cá nhân hóa (Thiết kế mở rộng)",
            TEAL_ACCENT,
            TEAL_SOFT,
            [
                ("POST /auth/google", "Đăng nhập OAuth2 (UC-10)"),
                ("GET/PUT /me/preferences", "Hồ sơ sở thích & lọc mềm"),
                ("POST /me/feedback", "Ghi nhận phản hồi nguồn"),
            ],
        ),
    ]
    ay = 1.32
    a_heights = [1.84, 1.84, 1.48]
    for (g_title, accent, fill, eps), h in zip(api_groups, a_heights):
        add_rect(
            slide, left=0.35, top=ay, width=4.68, height=h,
            fill=fill, border=BORDER_GRAY, border_pt=0.9, rounded=True, corner_radius=0.07,
        )
        add_rect(slide, left=0.35, top=ay, width=0.09, height=h, fill=accent)
        add_textbox(
            slide, left=0.52, top=ay + 0.07, width=4.42, height=0.28,
            text=g_title, font_size=12.5, bold=True, color=HUST_RED_DARK if accent != TEAL_ACCENT else TEAL_ACCENT,
        )
        tb = slide.shapes.add_textbox(Inches(0.52), Inches(ay + 0.37), Inches(4.42), Inches(h - 0.42))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.01)
        for i, (ep, desc) in enumerate(eps):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.space_after = Pt(4.0)
            r1 = p.add_run()
            r1.text = ep + "  "
            r1.font.name = FONT_MONO
            r1.font.size = Pt(9.8)
            r1.font.bold = True
            r1.font.color.rgb = INK_DARK
            r2 = p.add_run()
            r2.text = "— " + desc
            r2.font.name = FONT_MAIN
            r2.font.size = Pt(10.8)
            r2.font.color.rgb = INK_MUTED
        ay += h + 0.13

    # RIGHT: 4 Guardrail Layers
    add_textbox(
        slide, left=5.22, top=0.92, width=4.43, height=0.32,
        text="4 Lớp Guardrails & Quản trị Ngân sách",
        font_size=14.5, bold=True, color=HUST_RED_DARK,
    )
    guards = [
        (
            "SessionBudget Gate",
            "Kiểm tra trước mỗi lần gọi LLM: trần 150k token, ≤ 3 vòng lặp, ≤ 2 lần viết lại, timeout 300s.",
            HUST_RED,
            HUST_RED_SOFT,
        ),
        (
            "Citation Guardrail (No Citation, No Claim)",
            "Mọi luận điểm phải có [^REF_X], evidence khớp chunk nguồn, URL sống (2xx/3xx HEAD/GET) & DOI resolve.",
            HUST_RED,
            BG_CARD,
        ),
        (
            "Content Safety & Chống Prompt Injection",
            "Lọc nội dung độc hại; cô lập văn bản Web/PDF như dữ liệu; read_url chặn IP nội bộ (SSRF).",
            HUST_GOLD,
            HUST_GOLD_SOFT,
        ),
        (
            "Rate Limiting & Caching",
            "aiolimiter (Semantic Scholar 1 req/s), tenacity exponential backoff & SQLite cache chống lỗi 429.",
            TEAL_ACCENT,
            TEAL_SOFT,
        ),
    ]
    gy = 1.32
    for title, body, accent, fill in guards:
        _add_info_card(
            slide, left=5.22, top=gy, width=4.43, height=1.26,
            title=title, body=body, accent=accent, fill=fill,
            title_size=12.5, body_size=11.4,
        )
        gy += 1.38

    add_slide_number(slide, slide_num)


def build_tech_decisions_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 19: Software Process (Agile Spiral) & 4 Technology Trade-off Decisions."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "2.10 Quy trình Phát triển & Quyết định Công nghệ")

    # Top banner: Agile Iterative Spiral process
    add_rect(
        slide, left=0.35, top=0.90, width=9.30, height=0.94,
        fill=HUST_RED_SOFT, border=HUST_RED, border_pt=1.0, rounded=True, corner_radius=0.07,
    )
    add_rect(slide, left=0.35, top=0.90, width=0.10, height=0.94, fill=HUST_RED)
    add_textbox(
        slide, left=0.56, top=0.96, width=8.95, height=0.28,
        text="Quy trình phát triển: Agile Iterative Spiral (Xoắn ốc lặp cho AI Agent)",
        font_size=13.5, bold=True, color=HUST_RED_DARK,
    )
    add_textbox(
        slide, left=0.56, top=1.27, width=8.95, height=0.48,
        text="Do đầu ra LLM mang tính bất định, hệ thống lặp theo chu trình: Xây dựng → Đo thực nghiệm → Phản tư → Tinh chỉnh Prompt & Guardrails.",
        font_size=12.2, color=INK_DARK,
    )

    # 2x2 Grid: 4 Technology Trade-off Decisions
    decisions = [
        (
            "01 · LangGraph thay vì CrewAI / AutoGen",
            "CrewAI/AutoGen dễ gặp Agent Drift và lặp tốn token. LangGraph quản lý state machine xác định, hỗ trợ native interrupt() & Checkpointer bền vững.",
            "Đánh đổi: cần thiết kế đồ thị & cạnh điều kiện chi tiết hơn.",
            HUST_RED,
        ),
        (
            "02 · Neo4j Pluggable (ENABLE_NEO4J)",
            "MVP cốt lõi (F01–F06) chạy độc lập với PostgreSQL + Qdrant. Tắt Neo4j không gián đoạn pipeline, tiết kiệm RAM và tránh over-engineering.",
            "Lợi ích: dễ bật khi cần khám phá đồ thị tri thức (UC-09).",
            HUST_GOLD,
        ),
        (
            "03 · Gemini 2.5 Flash + Lớp trừu tượng .env",
            "Ngữ cảnh 1M token, JSON Schema chuẩn, chi phí thấp (~$0.30 vào / $2.50 ra mỗi 1M token). Tách tên model ra .env qua LLMService.",
            "Giảm rủi ro: tránh lệ thuộc khi Google ngừng model cũ.",
            TEAL_ACCENT,
        ),
        (
            "04 · Embedding gemini-embedding-001 (768d)",
            "Chuyển từ text-embedding-004 (ngừng 01/2026) sang gemini-embedding-001, cố định 768 chiều qua cấu hình động output_dimensionality.",
            "Đồng bộ: nhất quán schema Qdrant & tiết kiệm bộ nhớ vector.",
            HUST_RED_DARK,
        ),
    ]

    cw = 4.54
    ch = 2.22
    gx = 0.22
    gy = 0.22
    for idx, (title, body, tradeoff, accent) in enumerate(decisions):
        r, c = divmod(idx, 2)
        x = 0.35 + c * (cw + gx)
        y = 2.04 + r * (ch + gy)

        add_rect(
            slide, left=x, top=y, width=cw, height=ch,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=1.0, rounded=True, corner_radius=0.07,
        )
        add_rect(slide, left=x, top=y, width=cw, height=0.09, fill=accent)
        add_textbox(
            slide, left=x + 0.16, top=y + 0.18, width=cw - 0.32, height=0.34,
            text=title, font_size=13.5, bold=True, color=accent,
        )
        add_textbox(
            slide, left=x + 0.16, top=y + 0.56, width=cw - 0.32, height=1.10,
            text=body, font_size=12.0, color=INK_DARK, line_spacing=1.20,
        )
        add_rect(slide, left=x + 0.16, top=y + 1.68, width=cw - 0.32, height=0.02, fill=BORDER_GRAY)
        add_textbox(
            slide, left=x + 0.16, top=y + 1.75, width=cw - 0.32, height=0.40,
            text=tradeoff, font_size=11.0, italic=True, color=INK_LIGHT,
        )

    add_slide_number(slide, slide_num)


def build_part(bundle: TemplateBundle, start_slide_num: int = 14) -> int:
    """Build all 6 slides of Part 2b (System Design & Tech Decisions) and return next slide number."""
    n = start_slide_num
    build_component_arch_slide(bundle, n); n += 1
    build_deployment_arch_slide(bundle, n); n += 1
    build_langgraph_design_slide(bundle, n); n += 1
    build_database_design_slide(bundle, n); n += 1
    build_api_guardrails_slide(bundle, n); n += 1
    build_tech_decisions_slide(bundle, n); n += 1
    return n
