"""Shared HUST 2022 Red (4:3) template helpers and design tokens."""
from __future__ import annotations

import io
from pathlib import Path
from typing import Iterable

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Paths
SLIDE_ROOT = Path(__file__).resolve().parent.parent
BUILDER_DIR = Path(__file__).resolve().parent
TEMPLATE_PATH = SLIDE_ROOT / "HUST_PPT_template_2022_RED_4x3.pptx"
USER_BASE_SLIDES_PATH = BUILDER_DIR / "base_slides_1_2.pptx"
OUTPUT_PATH = SLIDE_ROOT / "MOWSIS_Project3_v1_0.pptx"

# Exact colors sampled from HUST_PPT_template_2022_RED_4x3.pptx
HUST_RED = RGBColor(0xC0, 0x20, 0x34)
HUST_RED_DARK = RGBColor(0x8F, 0x15, 0x24)
HUST_RED_SOFT = RGBColor(0xFD, 0xF2, 0xF4)
HUST_GOLD = RGBColor(0xE5, 0x9C, 0x0A)
HUST_GOLD_SOFT = RGBColor(0xFF, 0xF7, 0xE6)

INK_DARK = RGBColor(0x1E, 0x29, 0x3B)
INK_MUTED = RGBColor(0x47, 0x55, 0x69)
INK_LIGHT = RGBColor(0x64, 0x74, 0x8B)
BORDER_GRAY = RGBColor(0xE2, 0xE8, 0xF0)
BG_CARD = RGBColor(0xF8, 0xFA, 0xFC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEAL_ACCENT = RGBColor(0x0F, 0x76, 0x6E)
TEAL_SOFT = RGBColor(0xF0, 0xFD, 0xFA)

# Typography (clean Vietnamese diacritics on Windows PowerPoint)
FONT_MAIN = "Segoe UI"
FONT_MONO = "Consolas"

# Layout indices from HUST_PPT_template_2022_RED_4x3.pptx
LAYOUT_SPLASH = 0         # Full red background with centered HUST logo
LAYOUT_DIVIDER = 1        # Full red background with circle center (Section Divider)
LAYOUT_COVER = 2          # White background, red dot arc on right, ONE LOVE footer
LAYOUT_CONTENT = 3        # Red header + thin gold line + full HUST logo footer
LAYOUT_TWO_COL = 4        # Red header + thick gold bar + 2 content + full logo footer
LAYOUT_CONTENT_MIN = 5    # Red header + thin gold line + small shield footer
LAYOUT_SIDEBAR_RED = 7    # Left red HUST sidebar (3.55") + white right canvas
LAYOUT_THANKYOU = 12      # Left red HUST sidebar + clean right canvas


class TemplateBundle:
    """Presentation loaded from the HUST template plus extracted template assets."""

    def __init__(self, prs: Presentation, hust_logo_bytes: bytes | None) -> None:
        self.prs = prs
        self.hust_logo_bytes = hust_logo_bytes


def load_clean_template(template_path: Path = TEMPLATE_PATH) -> TemplateBundle:
    """Load the HUST template, extract its cover logo, and remove sample slides."""
    prs = Presentation(str(template_path))

    # Extract the official HUST logo picture from sample Slide 3 before clearing slides
    hust_logo_bytes: bytes | None = None
    if len(prs.slides) >= 3:
        for shape in prs.slides[2].shapes:
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                hust_logo_bytes = shape.image.blob
                break

    # Remove all sample slides cleanly while preserving Slide Master & Layouts
    sld_id_lst = prs.slides._sldIdLst  # noqa: SLF001
    for sld_id in list(sld_id_lst):
        r_id = sld_id.rId
        prs.part.drop_rel(r_id)
        sld_id_lst.remove(sld_id)

    return TemplateBundle(prs=prs, hust_logo_bytes=hust_logo_bytes)


def load_user_base(base_path: Path = USER_BASE_SLIDES_PATH) -> TemplateBundle:
    """Load the user-edited slides 1-2 directly, preserving every manual edit & all HUST layouts."""
    prs = Presentation(str(base_path))
    return TemplateBundle(prs=prs, hust_logo_bytes=None)


def add_slide(prs: Presentation, layout_idx: int, clear_placeholders: bool = True):
    """Add a slide from a template layout and optionally clear unused empty placeholders."""
    slide = prs.slides.add_slide(prs.slide_layouts[layout_idx])
    if clear_placeholders:
        for shape in list(slide.placeholders):
            sp = shape._element  # noqa: SLF001
            sp.getparent().remove(sp)
    return slide


def add_textbox(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str = "",
    *,
    font_size: float = 14,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = INK_DARK,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    font_name: str = FONT_MAIN,
    line_spacing: float | None = None,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)

    if text:
        p = tf.paragraphs[0]
        p.alignment = align
        if line_spacing is not None:
            p.line_spacing = line_spacing
        run = p.add_run()
        run.text = text
        run.font.name = font_name
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color
    return tb


def add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    *,
    fill: RGBColor | None = None,
    border: RGBColor | None = None,
    border_pt: float = 1.0,
    rounded: bool = False,
    corner_radius: float = 0.08,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(
        shape_type, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    if rounded and shape.adjustments:
        shape.adjustments[0] = corner_radius

    if fill is not None:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
    else:
        shape.fill.background()

    if border is not None:
        shape.line.color.rgb = border
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()

    return shape


def add_pill_badge(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    *,
    fill: RGBColor = HUST_RED,
    text_color: RGBColor = WHITE,
    font_size: float = 10.5,
    bold: bool = True,
):
    shape = add_rect(
        slide, left, top, width, height, fill=fill, border=None, rounded=True, corner_radius=0.5
    )
    tf = shape.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.08)
    tf.margin_right = Inches(0.08)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = text
    run.font.name = FONT_MAIN
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = text_color
    return shape


def add_header_title(slide, title: str, subtitle: str | None = None) -> None:
    """Place a white title inside the red HUST header bar of content layouts."""
    add_textbox(
        slide,
        left=0.32,
        top=0.10,
        width=9.35,
        height=0.46,
        text=title,
        font_size=19,
        bold=True,
        color=WHITE,
        valign=MSO_ANCHOR.MIDDLE,
    )
    if subtitle:
        add_textbox(
            slide,
            left=0.32,
            top=0.80,
            width=9.35,
            height=0.32,
            text=subtitle,
            font_size=11.5,
            italic=True,
            color=INK_MUTED,
        )


def add_slide_number(slide, number: int, color: RGBColor = HUST_RED) -> None:
    """Render slide number at the exact footer-right spot of the HUST template."""
    add_textbox(
        slide,
        left=8.90,
        top=7.08,
        width=0.85,
        height=0.32,
        text=str(number),
        font_size=10.5,
        bold=True,
        color=color,
        align=PP_ALIGN.RIGHT,
        valign=MSO_ANCHOR.MIDDLE,
    )


def add_hust_logo(slide, logo_bytes: bytes | None, left: float = 0.45, top: float = 0.42, width: float = 2.15):
    """Insert the extracted official HUST logo onto a slide."""
    if not logo_bytes:
        return None
    return slide.shapes.add_picture(io.BytesIO(logo_bytes), Inches(left), Inches(top), width=Inches(width))


def add_rich_lines(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    lines: Iterable[tuple[str, str]],
    *,
    label_size: float = 12,
    value_size: float = 12,
    label_color: RGBColor = HUST_RED_DARK,
    value_color: RGBColor = INK_DARK,
    space_after_pt: float = 6,
):
    """Add key-value lines with bold colored labels and clean body values."""
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)

    for idx, (label, value) in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after_pt)
        p.line_spacing = 1.18

        r1 = p.add_run()
        r1.text = label
        r1.font.name = FONT_MAIN
        r1.font.size = Pt(label_size)
        r1.font.bold = True
        r1.font.color.rgb = label_color

        r2 = p.add_run()
        r2.text = value
        r2.font.name = FONT_MAIN
        r2.font.size = Pt(value_size)
        r2.font.bold = False
        r2.font.color.rgb = value_color

    return tb
