"""Part 5 & Part 6: Packaging, Security Audit, Risk Management (Ch. 9), Conclusion & Thank You (Slides 32-37)."""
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
    LAYOUT_THANKYOU,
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
IMG_W7 = REPO_ROOT / "report" / "weekly" / "images_week7"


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
) -> None:
    if frame_border is not None:
        add_rect(
            slide, left=box_left, top=box_top, width=box_w, height=box_h,
            fill=frame_fill, border=frame_border, border_pt=0.85, rounded=True, corner_radius=0.05,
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
    font_size: float = 10.8,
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


def _add_bullets(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    items: list[tuple[str, str]],
    *,
    font_size: float = 11.8,
    space_after: float = 6.0,
    bullet_color: RGBColor = HUST_RED,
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
        rb.font.color.rgb = bullet_color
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


def build_section5_divider(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 32: Section 05 Divider."""
    slide = add_slide(bundle.prs, LAYOUT_DIVIDER, clear_placeholders=True)

    add_pill_badge(
        slide, left=4.15, top=2.12, width=1.70, height=0.40,
        text="PHẦN 05", fill=HUST_GOLD, text_color=INK_DARK, font_size=13.0,
    )
    add_textbox(
        slide, left=1.20, top=2.70, width=7.60, height=1.55,
        text="Đóng gói, Kiểm toán Bảo mật\n& Quản trị Rủi ro",
        font_size=33, bold=True, color=WHITE,
        align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE, line_spacing=1.22,
    )
    add_rect(slide, left=4.20, top=4.42, width=1.60, height=0.05, fill=HUST_GOLD)
    add_textbox(
        slide, left=0.90, top=4.68, width=8.20, height=0.60,
        text="Kiểm thử tự động CI  ·  Docker Production (5/5)  ·  Kiểm toán 10/10 PASS  ·  7 Rủi ro R-01..R-07",
        font_size=14.0, color=WHITE, align=PP_ALIGN.CENTER,
    )
    add_slide_number(slide, slide_num, color=WHITE)


def build_testing_docker_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 33: Automated Quality Gates (124 Unit + 4 E2E) & Live Docker Production (5/5 healthy)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "5.1 Kiểm thử Tự động (CI) & Đóng gói Docker Production")

    # Top 4 KPI tiles
    kpis = [
        ("124 PASSED", "Unit Tests (100% offline,\nchặn socket mạng)", HUST_RED),
        ("4 / 4 PASS", "Playwright Browser E2E\n(Chromium headless)", HUST_GOLD),
        ("0 ERRORS", "Ruff Lint & Mypy Strict\ntrên 77 file nguồn", TEAL_ACCENT),
        ("5 / 5 HEALTHY", "Docker Prod Containers\n(Frontend chỉ 15.3 MB)", HUST_RED_DARK),
    ]
    kw = 2.22
    kgap = 0.14
    for idx, (num, label, accent) in enumerate(kpis):
        x = 0.35 + idx * (kw + kgap)
        add_rect(
            slide, left=x, top=0.92, width=kw, height=1.34,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=1.0, rounded=True, corner_radius=0.08,
        )
        add_rect(slide, left=x, top=0.92, width=kw, height=0.09, fill=accent)
        add_textbox(
            slide, left=x + 0.08, top=1.08, width=kw - 0.16, height=0.44,
            text=num, font_size=18.5, bold=True, color=accent, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
        )
        add_textbox(
            slide, left=x + 0.08, top=1.56, width=kw - 0.16, height=0.62,
            text=label, font_size=10.8, color=INK_MUTED, align=PP_ALIGN.CENTER, line_spacing=1.15,
        )

    # Middle-Left: Playwright E2E screenshot + CI coverage
    add_rect(slide, left=0.35, top=2.42, width=4.65, height=0.36, fill=HUST_RED, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=0.45, top=2.43, width=4.45, height=0.34,
        text="Minh chứng Playwright E2E (4 kịch bản trình duyệt thật)",
        font_size=11.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    _add_fitted_picture(
        slide, IMG_W7 / "01_playwright_e2e_results.png",
        box_left=0.35, box_top=2.84, box_w=4.65, box_h=1.52,
        frame_fill=RGBColor(0x0F, 0x17, 0x2A),
    )
    add_rect(
        slide, left=0.35, top=4.46, width=4.65, height=2.28,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=0.9, rounded=True, corner_radius=0.07,
    )
    add_textbox(
        slide, left=0.50, top=4.54, width=4.38, height=0.28,
        text="4 kịch bản E2E & Cổng CI GitHub Actions",
        font_size=12.5, bold=True, color=HUST_RED_DARK,
    )
    _add_bullets(
        slide, left=0.50, top=4.86, width=4.38, height=1.80,
        items=[
            ("Happy Path: ", "Đủ 3 chốt HITL, xuất .md/.pdf/.bib & mở Popover."),
            ("Cancel & Rewrite 2/2: ", "Hủy phiên tức thì; chặn lượt viết lại thứ 3 (409)."),
            ("Reload Recovery: ", "F5 tải lại trang vẫn khôi phục modal HITL từ DB."),
            ("Frontend Build: ", "Vite + tsc PASS, npm audit = 0 lỗ hổng."),
        ],
        font_size=11.0, space_after=4.5,
    )

    # Middle-Right: Live Docker Production Verification (P1)
    add_rect(slide, left=5.18, top=2.42, width=4.47, height=0.36, fill=TEAL_ACCENT, rounded=True, corner_radius=0.14)
    add_textbox(
        slide, left=5.28, top=2.43, width=4.27, height=0.34,
        text="Kiểm chứng Live Docker Production (P1)",
        font_size=11.8, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(
        slide, left=5.18, top=2.84, width=4.47, height=3.90,
        fill=TEAL_SOFT, border=BORDER_GRAY, border_pt=0.9, rounded=True, corner_radius=0.07,
    )
    _add_bullets(
        slide, left=5.34, top=2.98, width=4.18, height=3.66,
        items=[
            ("5/5 Container Healthy: ", "postgres, qdrant, neo4j, backend & frontend cùng lên trạng thái Up (healthy) bằng 1 lệnh."),
            ("Alembic & Checkpointer: ", "Tự động tạo 11 bảng PostgreSQL (ORM + AsyncPostgresSaver) lúc khởi động."),
            ("Backend Non-Root: ", "Chạy bằng user mowsis (uid=1000), không lộ khóa API vào image."),
            ("Frontend Siêu nhẹ: ", "Multi-stage Alpine + Nginx chỉ 15.3 MB; reverse proxy /, /api/v1, /docs & WebSocket."),
            ("Smoke Test Live OK: ", "Đã xác nhận HTTP /health, /openapi.json, Neo4j /graph và bắt tay WS ws://localhost:3000/ws/..."),
        ],
        font_size=11.4, space_after=8.0, bullet_color=TEAL_ACCENT,
    )
    add_slide_number(slide, slide_num)


def build_security_audit_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 34: Security Audit Checklist (10/10 PASS from docs/security_audit.md)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "5.2 Kiểm toán Bảo mật Hệ thống (10/10 Hạng mục PASS)")

    # 2x2 Security Pillar Grid covering all 10 verified audit items
    pillars = [
        (
            "1. Bí mật, Cấu hình & Nhật ký (Hạng mục 1, 2, 9)",
            HUST_RED,
            [
                ("Quét toàn kho Git: ", "0 bí mật bị lộ (AIzaSy, sk-ant, tvly, private key)."),
                ("Không mật khẩu mặc định: ", "Cấu hình .env rỗng mặc định; Docker bắt buộc biến môi trường."),
                ("Vệ sinh nhật ký (Log Hygiene): ", "0 dòng logger ghi api_key/password; chỉ ghi metadata cấu trúc."),
            ],
        ),
        (
            "2. Bảo vệ API, Mạng & Chống SSRF (Hạng mục 3, 4, 5)",
            HUST_GOLD,
            [
                ("Rate Limit 60 req/phút/IP: ", "Cửa sổ trượt trên /api/v1/*, trả 429 kèm Retry-After."),
                ("HTTP Security Headers: ", "Gắn nosniff, X-Frame-Options, Referrer-Policy ở cả FastAPI & Nginx."),
                ("Chống SSRF (read_url): ", "Chặn IP nội bộ/loopback/metadata kể cả từng bước redirect (≤ 5 hop)."),
            ],
        ),
        (
            "3. Dữ liệu, Upload & An toàn AI (Hạng mục 6, 7, 8)",
            TEAL_ACCENT,
            [
                ("Upload PDF an toàn: ", "Kiểm magic bytes %PDF-, ≤ 25 MB, lọc tên file, lưu ngoài web root."),
                ("Chống Prompt Injection: ", "Bọc dữ liệu Web/PDF bằng delimiter thụ động + kiểm Content Safety."),
                ("Cô lập phiên (session_id): ", "Lọc cứng trên Qdrant, khóa ghép Neo4j MERGE & khóa ngoại Postgres."),
            ],
        ),
        (
            "4. Phụ thuộc, Container & Riêng tư (Mục 10)",
            HUST_RED_DARK,
            [
                ("Vá lỗ hổng Frontend: ", "Đã vá 2 lỗi High react-router → npm audit --omit=dev = 0 lỗ hổng."),
                ("Phân tích tĩnh & Container: ", "Ruff quy tắc bảo mật S (Bandit) = 0 lỗi; Backend chạy USER mowsis."),
                ("Khuyến cáo Free Tier: ", "Minh bạch lưu ý quyền riêng tư khi dùng API miễn phí với PDF nhạy cảm."),
            ],
        ),
    ]

    cw = 4.54
    ch = 2.74
    gx = 0.22
    gy = 0.22
    for idx, (title, accent, items) in enumerate(pillars):
        r, c = divmod(idx, 2)
        x = 0.35 + c * (cw + gx)
        y = 0.96 + r * (ch + gy)

        add_rect(
            slide, left=x, top=y, width=cw, height=ch,
            fill=BG_CARD, border=BORDER_GRAY, border_pt=1.0, rounded=True, corner_radius=0.07,
        )
        add_rect(slide, left=x, top=y, width=cw, height=0.40, fill=accent)
        add_textbox(
            slide, left=x + 0.14, top=y + 0.03, width=cw - 0.28, height=0.34,
            text=title, font_size=11.8, bold=True, color=WHITE if accent != HUST_GOLD else INK_DARK,
            valign=MSO_ANCHOR.MIDDLE,
        )
        _add_bullets(
            slide, left=x + 0.14, top=y + 0.50, width=cw - 0.26, height=ch - 0.58,
            items=items, font_size=11.3, space_after=6.5, bullet_color=accent,
        )

    add_slide_number(slide, slide_num)


def build_risk_management_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 35: Risk Matrix R-01..R-07 paired with actual v1.0 mitigation evidence (Chapter 9)."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "5.3 Quản trị Rủi ro & Kết quả Giảm thiểu Thực tế (R-01 – R-07)")

    rows = [
        ("Mã", "Rủi ro & Mức độ", "Giải pháp đã hiện thực hóa & Kiểm chứng trong Bản v1.0"),
        ("R-01", "Scholar rate limit (Cao)", "aiolimiter (1.2s) + tenacity backoff + cache SQLite 7 ngày + fallback Tavily khi 429."),
        ("R-02", "Vượt token / lặp vô tận (Cao)", "SessionBudget trần 150k & circuit breaker 3 vòng — thực đo chỉ 41.5k token (~28% trần)."),
        ("R-03", "Ảo giác & gán nhầm nguồn (TB)", "Citation Guardrail đạt 100% link hợp lệ (chặn 37 link chết, 4 REF ảo, 17 câu thiếu nguồn)."),
        ("R-04", "PDF đa cột / scan lỗi chữ (TB)", "pymupdf4llm bảo toàn bảng Markdown + tự phát hiện & cảnh báo PDF thiếu text layer."),
        ("R-05", "Model ngừng hỗ trợ / đổi giá (Cao)", "Tách tên model ra .env qua LLMService — đã chuyển mượt sang gemini-embedding-001."),
        ("R-06", "Bộ lọc sở thích cạn nguồn (TB)", "Thiết kế cơ chế lọc mềm (soft penalty), tự nới lỏng & Hoàn tác (phạm vi mở rộng UC-13)."),
        ("R-07", "Viết lại HITL 3 không hội tụ (TB)", "Giới hạn cứng tối đa 2 lần viết lại (test E2E xác nhận chặn lượt 3 bằng HTTP 409)."),
    ]

    tbl_shape = slide.shapes.add_table(len(rows), 3, Inches(0.35), Inches(0.92), Inches(9.30), Inches(5.80))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(0.75)
    tbl.columns[1].width = Inches(2.55)
    tbl.columns[2].width = Inches(6.00)

    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            if r_idx == 0:
                _style_cell(cell, val, font_size=11.8, bold=True, color=WHITE, fill=HUST_RED)
            else:
                bg = BG_CARD if r_idx % 2 == 1 else WHITE
                is_high = "(Cao)" in row[1]
                if c_idx == 0:
                    _style_cell(
                        cell, val, font_size=11.4, bold=True,
                        color=HUST_RED_DARK if is_high else TEAL_ACCENT,
                        fill=HUST_RED_SOFT if is_high else TEAL_SOFT,
                        align=PP_ALIGN.CENTER,
                    )
                elif c_idx == 1:
                    _style_cell(cell, val, font_size=11.2, bold=True, color=INK_DARK, fill=bg)
                else:
                    _style_cell(cell, val, font_size=11.2, bold=False, color=INK_DARK, fill=bg)

    add_slide_number(slide, slide_num)


def build_conclusion_roadmap_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 36: Part 06 — Summary of v1.0 Achievements & v1.1 Upgrade Roadmap."""
    slide = add_slide(bundle.prs, LAYOUT_CONTENT, clear_placeholders=True)
    add_header_title(slide, "6.1 Tổng kết Mốc v1.0 & Lộ trình Nâng cấp v1.1")

    # LEFT: v1.0 Achieved Milestones
    add_rect(slide, left=0.35, top=0.92, width=4.54, height=0.44, fill=TEAL_ACCENT, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=0.48, top=0.95, width=4.28, height=0.38,
        text="THÀNH QUẢ ĐẠT ĐƯỢC Ở MỐC v1.0",
        font_size=12.8, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(
        slide, left=0.35, top=1.44, width=4.54, height=5.28,
        fill=TEAL_SOFT, border=BORDER_GRAY, border_pt=0.9, rounded=True, corner_radius=0.07,
    )
    _add_bullets(
        slide, left=0.52, top=1.58, width=4.22, height=5.00,
        items=[
            ("Hệ thống Full-Stack hoàn chỉnh: ", "LangGraph 10 node (3 chốt HITL độc lập), React 19 UI, WebSocket v1, PostgreSQL/Qdrant/Neo4j."),
            ("Kiểm chứng thực nghiệm 45/45 runs: ", "100% Citation Validity, 3/3 TC10 từ chối bịa đặt, ANL 2.10, chi phí $0.0359 (rẻ 2.8×), độ trễ 138.7s."),
            ("Ablation chứng minh kiến trúc: ", "Reflector giữ +35.5% Coverage; Citation Guard chặn 37 link chết & 4 REF ảo; HITL thêm < 3.5s."),
            ("Sẵn sàng vận hành: ", "124 unit + 4 E2E PASS, 0 lỗi Ruff/Mypy, kiểm toán bảo mật 10/10, Docker Prod 5/5 healthy & Demo Offline."),
        ],
        font_size=11.8, space_after=10.0, bullet_color=TEAL_ACCENT,
    )

    # RIGHT: v1.1 Upgrade Plan (P2 -> P5)
    add_rect(slide, left=5.11, top=0.92, width=4.54, height=0.44, fill=HUST_RED, rounded=True, corner_radius=0.12)
    add_textbox(
        slide, left=5.24, top=0.95, width=4.28, height=0.38,
        text="ĐỊNH HƯỚNG NÂNG CẤP GIAI ĐOẠN v1.1",
        font_size=12.8, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    add_rect(
        slide, left=5.11, top=1.44, width=4.54, height=5.28,
        fill=HUST_RED_SOFT, border=BORDER_GRAY, border_pt=0.9, rounded=True, corner_radius=0.07,
    )
    _add_bullets(
        slide, left=5.28, top=1.58, width=4.22, height=5.00,
        items=[
            ("P2 · Chunking & PDF dài ($0 API): ", "Cắt theo Markdown/Table giữ header bảng, ưu tiên Abstract/Results/Conclusion (12 chunk cho PDF), Structural Preview & Upload-first."),
            ("P3 · Guardrail đầu vào & HITL 1 mới: ", "Chặn câu hỏi ngoài CNTT 2 tầng, hiển thị giải thích (rationale), chế độ mục tiêu & đề xuất lại kế hoạch (replan)."),
            ("P4 · HITL 3 & Song ngữ ENG/VIE: ", "Sửa cục bộ từng phần (Surgical Edit), lưu lịch sử & rollback, tìm bổ sung có giới hạn & dịch báo cáo bảo toàn [^REF_X]."),
            ("Mục tiêu nâng Faithfulness & SRR: ", "Kết hợp model Synthesizer mạnh hơn và lọc nguồn tốt hơn để tiệm cận ngưỡng 95% / 85%."),
        ],
        font_size=11.6, space_after=9.5, bullet_color=HUST_RED,
    )
    add_slide_number(slide, slide_num)


def build_thank_you_slide(bundle: TemplateBundle, slide_num: int) -> None:
    """Slide 37: Closing Thank You Slide using HUST Layout 12 (Left Red Sidebar + Clean Right)."""
    slide = add_slide(bundle.prs, LAYOUT_THANKYOU, clear_placeholders=True)

    add_pill_badge(
        slide, left=4.05, top=1.78, width=2.45, height=0.38,
        text="PROJECT 3 · MỐC v1.0", fill=HUST_RED_SOFT, text_color=HUST_RED_DARK, font_size=11.0,
    )
    add_textbox(
        slide, left=4.05, top=2.36, width=5.45, height=0.95,
        text="TRÂN TRỌNG CẢM ƠN!",
        font_size=34, bold=True, color=HUST_RED,
    )
    add_rect(slide, left=4.05, top=3.36, width=1.80, height=0.06, fill=HUST_RED)
    add_rect(slide, left=5.92, top=3.36, width=0.80, height=0.06, fill=HUST_GOLD)

    add_textbox(
        slide, left=4.05, top=3.68, width=5.45, height=0.82,
        text=(
            "Kính mong nhận được ý kiến góp ý của cô TS. Nguyễn Thị Oanh\n"
            "để nhóm hoàn thiện tốt nhất cho bản nâng cấp v1.1 và bảo vệ cuối kỳ."
        ),
        font_size=13.5, color=INK_DARK, line_spacing=1.30,
    )

    # Compact footer reference card
    add_rect(
        slide, left=4.05, top=4.84, width=5.40, height=1.54,
        fill=BG_CARD, border=BORDER_GRAY, border_pt=0.9, rounded=True, corner_radius=0.07,
    )
    add_rect(slide, left=4.05, top=4.84, width=0.08, height=1.54, fill=HUST_RED)
    add_textbox(
        slide, left=4.28, top=4.98, width=5.06, height=1.28,
        text=(
            "Nhóm thực hiện: Nguyễn Đình Hoàng & Lục Anh Tuấn\n"
            "Đề tài: MOWSIS — AI Deep Research Agent (Tag v1.0)\n"
            "Mã nguồn: github.com/hoangthcslt/PROJECT3_Deep_Research_Agent"
        ),
        font_size=12.0, color=INK_MUTED, line_spacing=1.36,
    )
    add_slide_number(slide, slide_num, color=HUST_RED)


def build_part(bundle: TemplateBundle, start_slide_num: int = 32) -> int:
    n = start_slide_num
    build_section5_divider(bundle, n); n += 1
    build_testing_docker_slide(bundle, n); n += 1
    build_security_audit_slide(bundle, n); n += 1
    build_risk_management_slide(bundle, n); n += 1
    build_conclusion_roadmap_slide(bundle, n); n += 1
    build_thank_you_slide(bundle, n); n += 1
    return n
