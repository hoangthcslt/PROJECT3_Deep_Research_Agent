"""Part 0: Cover slide (Slide 1) & Agenda / Table of Contents (Slide 2)."""
from __future__ import annotations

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
    LAYOUT_COVER,
    LAYOUT_SIDEBAR_RED,
    TEAL_ACCENT,
    TEAL_SOFT,
    WHITE,
    TemplateBundle,
    add_hust_logo,
    add_pill_badge,
    add_rect,
    add_rich_lines,
    add_slide,
    add_slide_number,
    add_textbox,
)


def build_cover_slide(bundle: TemplateBundle) -> None:
    """Slide 1: Cover slide using HUST Layout 2 (white canvas + red dot arc)."""
    slide = add_slide(bundle.prs, LAYOUT_COVER, clear_placeholders=True)

    # Top-left official HUST logo extracted from template Slide 3 (clear white zone)
    add_hust_logo(slide, bundle.hust_logo_bytes, left=0.45, top=0.38, width=2.12)

    # School name placed cleanly below the logo (zero overlap with top-right red dot arc)
    add_rect(slide, left=0.45, top=1.12, width=0.05, height=0.46, fill=HUST_RED)
    add_textbox(
        slide,
        left=0.58,
        top=1.10,
        width=3.80,
        height=0.26,
        text="TRƯỜNG CNTT & TT – ĐHBK HÀ NỘI",
        font_size=11.5,
        bold=True,
        color=HUST_RED_DARK,
    )
    add_textbox(
        slide,
        left=0.58,
        top=1.35,
        width=4.10,
        height=0.24,
        text="School of Information and Communication Technology",
        font_size=9.0,
        italic=True,
        color=INK_MUTED,
    )

    # Course & Release Badges
    add_pill_badge(
        slide,
        left=0.45,
        top=1.80,
        width=2.30,
        height=0.34,
        text="HỌC PHẦN: PROJECT 3",
        fill=HUST_RED,
        text_color=WHITE,
        font_size=10.5,
    )
    add_pill_badge(
        slide,
        left=2.88,
        top=1.80,
        width=2.18,
        height=0.34,
        text="BÁO CÁO MỐC v1.0",
        fill=HUST_GOLD_SOFT,
        text_color=HUST_RED_DARK,
        font_size=10.5,
    )
    add_rect(
        slide,
        left=2.88,
        top=1.80,
        width=2.18,
        height=0.34,
        fill=None,
        border=HUST_GOLD,
        border_pt=1.0,
        rounded=True,
        corner_radius=0.5,
    )

    # Project Main Title (kept within x <= 7.20 so it stays clear of the right dot arc)
    add_textbox(
        slide,
        left=0.45,
        top=2.30,
        width=6.80,
        height=0.62,
        text="MOWSIS — AI DEEP RESEARCH AGENT",
        font_size=25.5,
        bold=True,
        color=HUST_RED,
    )

    # Project Vietnamese Subtitle
    add_textbox(
        slide,
        left=0.45,
        top=2.96,
        width=6.45,
        height=0.98,
        text=(
            "Hệ thống Hỗ trợ Khảo sát, Phân tích và Tổng hợp\n"
            "Tài liệu Khoa học ngành CNTT bằng AI Agent"
        ),
        font_size=16.0,
        bold=True,
        color=INK_DARK,
        line_spacing=1.24,
    )

    # Accent underline (red + gold duo)
    add_rect(slide, left=0.45, top=4.04, width=1.95, height=0.055, fill=HUST_RED)
    add_rect(slide, left=2.46, top=4.04, width=0.85, height=0.055, fill=HUST_GOLD)

    # Metadata Card (Students + Supervisor + Context)
    add_rect(
        slide,
        left=0.45,
        top=4.34,
        width=6.20,
        height=1.92,
        fill=BG_CARD,
        border=BORDER_GRAY,
        border_pt=1.0,
        rounded=True,
        corner_radius=0.06,
    )
    # Left red accent bar on card
    add_rect(slide, left=0.45, top=4.34, width=0.09, height=1.92, fill=HUST_RED)

    add_rich_lines(
        slide,
        left=0.69,
        top=4.51,
        width=5.82,
        height=1.62,
        lines=[
            ("Nhóm sinh viên:  ", "Nguyễn Đình Hoàng & Lục Anh Tuấn"),
            ("Giảng viên hướng dẫn:  ", "TS. Nguyễn Thị Oanh"),
            ("Đơn vị:  ", "Trường CNTT & TT – ĐHBK Hà Nội"),
            ("Kiến trúc cốt lõi:  ", "LangGraph (10 Nodes, 3 HITL) · No Citation, No Claim"),
        ],
        label_size=12.2,
        value_size=12.2,
        label_color=HUST_RED_DARK,
        value_color=INK_DARK,
        space_after_pt=7.5,
    )


def build_agenda_slide(bundle: TemplateBundle) -> None:
    """Slide 2: Agenda (Mục lục) using HUST Layout 7 (Red Left Sidebar + White Canvas)."""
    slide = add_slide(bundle.prs, LAYOUT_SIDEBAR_RED, clear_placeholders=True)

    # Right-side header block (x starts at 3.82, clear of the 3.55" left red sidebar)
    add_textbox(
        slide,
        left=3.84,
        top=0.28,
        width=5.80,
        height=0.26,
        text="CẤU TRÚC THUYẾT TRÌNH  ·  TỪ THIẾT KẾ ĐẾN THỰC NGHIỆM v1.0",
        font_size=9.5,
        bold=True,
        color=HUST_RED,
    )
    add_textbox(
        slide,
        left=3.84,
        top=0.52,
        width=5.80,
        height=0.48,
        text="NỘI DUNG TRÌNH BÀY",
        font_size=22,
        bold=True,
        color=INK_DARK,
    )
    add_rect(slide, left=3.84, top=1.04, width=1.45, height=0.05, fill=HUST_RED)
    add_rect(slide, left=5.34, top=1.04, width=0.65, height=0.05, fill=HUST_GOLD)

    # 6 Structured Sections bridging the initial proposal to actual v1.0 delivery
    sections = [
        (
            "01",
            "Bài toán, Hiện trạng & Yêu cầu Hệ thống",
            "Khảo sát tài liệu CNTT, so sánh Deep Research, tác nhân & SRS cốt lõi",
            "Định hình",
            HUST_RED,
            HUST_RED_SOFT,
            HUST_RED_DARK,
        ),
        (
            "02",
            "Phân tích & Thiết kế Kiến trúc",
            "Use Case, LangGraph 10 node (3 HITL), lưu trữ đa tầng & Guardrails",
            "Thiết kế",
            HUST_RED,
            HUST_RED_SOFT,
            HUST_RED_DARK,
        ),
        (
            "03",
            "Hiện thực hóa & Tiến độ Triển khai (v1.0)",
            "Lộ trình 7 tuần, điều chỉnh so với đề xuất, Web UI & xuất báo cáo",
            "Triển khai",
            HUST_GOLD,
            HUST_GOLD_SOFT,
            HUST_RED_DARK,
        ),
        (
            "04",
            "Đánh giá Thực nghiệm, Benchmark & Ablation",
            "30 runs (10 TC × 3), hiệu chỉnh Judge nhãn người & Ablation 3 lõi",
            "Kiểm chứng",
            HUST_GOLD,
            HUST_GOLD_SOFT,
            HUST_RED_DARK,
        ),
        (
            "05",
            "Đóng gói, Bảo mật & Quản trị Rủi ro",
            "CI 124 unit + 4 E2E, kiểm toán bảo mật, Docker Prod (5/5) & rủi ro",
            "Vận hành",
            TEAL_ACCENT,
            TEAL_SOFT,
            TEAL_ACCENT,
        ),
        (
            "06",
            "Tổng kết Mốc v1.0 & Định hướng v1.1",
            "Đối chiếu mục tiêu đạt được, hạn chế nhận diện & lộ trình nâng cấp",
            "Kết luận",
            TEAL_ACCENT,
            TEAL_SOFT,
            TEAL_ACCENT,
        ),
    ]

    start_y = 1.24
    card_h = 0.82
    gap = 0.12

    for idx, (num, title, desc, tag, num_fill, tag_fill, tag_color) in enumerate(sections):
        y = start_y + idx * (card_h + gap)

        # Card background
        add_rect(
            slide,
            left=3.84,
            top=y,
            width=5.82,
            height=card_h,
            fill=BG_CARD,
            border=BORDER_GRAY,
            border_pt=0.85,
            rounded=True,
            corner_radius=0.10,
        )

        # Number badge on the left of each card
        num_box = add_rect(
            slide,
            left=3.94,
            top=y + 0.12,
            width=0.56,
            height=0.58,
            fill=num_fill,
            border=None,
            rounded=True,
            corner_radius=0.18,
        )
        ntf = num_box.text_frame
        ntf.vertical_anchor = MSO_ANCHOR.MIDDLE
        np = ntf.paragraphs[0]
        np.alignment = PP_ALIGN.CENTER
        nr = np.add_run()
        nr.text = num
        nr.font.name = FONT_MAIN
        nr.font.size = Pt(14.5)
        nr.font.bold = True
        nr.font.color.rgb = WHITE

        # Phase tag on top-right of each card
        add_pill_badge(
            slide,
            left=8.60,
            top=y + 0.12,
            width=0.96,
            height=0.25,
            text=tag,
            fill=tag_fill,
            text_color=tag_color,
            font_size=8.5,
            bold=True,
        )

        # Section title
        add_textbox(
            slide,
            left=4.62,
            top=y + 0.11,
            width=3.95,
            height=0.28,
            text=title,
            font_size=12.5,
            bold=True,
            color=INK_DARK,
        )

        # Crisp single-line summary
        add_textbox(
            slide,
            left=4.62,
            top=y + 0.45,
            width=4.98,
            height=0.28,
            text=desc,
            font_size=9.5,
            color=INK_MUTED,
        )

    # Single-line storytelling legend aligned cleanly with footer
    add_textbox(
        slide,
        left=3.84,
        top=7.08,
        width=5.45,
        height=0.30,
        text="Mạch trình bày: [01–02] Thiết kế → [03–04] Triển khai & Thực nghiệm → [05–06] Đóng gói & Tổng kết",
        font_size=7.8,
        italic=True,
        color=INK_LIGHT,
        valign=MSO_ANCHOR.MIDDLE,
    )

    add_slide_number(slide, 2, color=HUST_RED)


def build_part(bundle: TemplateBundle) -> None:
    build_cover_slide(bundle)
    build_agenda_slide(bundle)
