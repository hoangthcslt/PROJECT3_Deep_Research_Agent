"""
Report Export Service (W5-4, UC-11).

Supports:
- Markdown (.md)
- BibTeX (.bib) compilable in Overleaf/LaTeX (@article when academic metadata complete, @misc fallback)
- PDF (.pdf) rendered from Markdown via PyMuPDF Story (no external GTK/WeasyPrint dependency)
"""

from __future__ import annotations

import html
import io
import re
from pathlib import Path
from typing import Any

import pymupdf

# Candidate directories containing full-UTF-8 TrueType fonts (Linux/Docker DejaVu & Noto, Windows Arial/Segoe)
_FONT_CANDIDATES: tuple[tuple[str, str, str], ...] = (
    # (family_name, regular_path, bold_path)
    ("DejaVu Sans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("Noto Sans", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
    ("DejaVu Sans", "C:/Windows/Fonts/DejaVuSans.ttf", "C:/Windows/Fonts/DejaVuSans-Bold.ttf"),
    ("Segoe UI", "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
    ("Arial", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
)


def _resolve_unicode_font() -> tuple[str, Path, Path | None] | None:
    """Locate an installed TrueType font with full Vietnamese UTF-8 glyph coverage."""
    for family, reg_str, bold_str in _FONT_CANDIDATES:
        reg_path = Path(reg_str)
        if reg_path.is_file():
            bold_path = Path(bold_str)
            return family, reg_path, (bold_path if bold_path.is_file() else None)
    return None

_BIBTEX_ESCAPES = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
}
_BIBTEX_ESCAPE_RE = re.compile(r"[\\&%$#_{}]")


def _escape_bibtex_text(value: str) -> str:
    """Escape LaTeX/BibTeX special characters in a single pass."""
    return _BIBTEX_ESCAPE_RE.sub(lambda m: _BIBTEX_ESCAPES[m.group(0)], value).strip()


def _sanitize_cite_key(ref_id: str, fallback_index: int) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "", ref_id or "")
    return cleaned or f"REF_{fallback_index}"


_CITE_TAG_RE = re.compile(r"\[\^(REF_[\w-]+)\]")


def filter_citations_by_markdown(
    citations: list[dict[str, Any]],
    markdown_content: str,
) -> list[dict[str, Any]]:
    """
    Return only sources actually cited (`[^REF_X]`) in the report body (Sections 1–4),
    preserving exact first-appearance order.
    """
    if not citations or not markdown_content:
        return []

    from app.services.report_sections import strip_references_section_from_report

    body = strip_references_section_from_report(markdown_content)
    by_id: dict[str, dict[str, Any]] = {}
    for src in citations:
        sid = str(src.get("source_id") or src.get("ref_id") or "").strip()
        if sid:
            by_id[sid] = src

    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for match in _CITE_TAG_RE.finditer(body):
        ref_id = match.group(1)
        if ref_id not in seen and ref_id in by_id:
            seen.add(ref_id)
            ordered.append(by_id[ref_id])

    return ordered


def generate_bibtex(citations: list[dict[str, Any]]) -> str:
    """
    Build a valid BibTeX file from session source citations.

    Per UC-11 & W5-4:
    - Uses `@article` when source is an academic paper with authors, year, and DOI.
    - Falls back to `@misc` with `howpublished = {\\url{...}}` whenever DOI or metadata is missing.
    """
    if not citations:
        return "% No citations available for this research session.\n"

    entries: list[str] = []
    for idx, src in enumerate(citations, start=1):
        cite_key = _sanitize_cite_key(str(src.get("source_id") or src.get("ref_id") or ""), idx)
        title = _escape_bibtex_text(str(src.get("title") or "Untitled Source"))
        authors_raw = src.get("authors") or []
        authors = " and ".join(_escape_bibtex_text(str(a)) for a in authors_raw if str(a).strip())
        year = src.get("year")
        doi = str(src.get("doi") or "").strip()
        url = str(src.get("url") or "").strip()
        source_type = str(src.get("source_type") or "webpage")

        is_complete_paper = source_type == "paper" and bool(authors) and bool(year) and bool(doi)
        if is_complete_paper:
            fields = [
                f"  author = {{{authors}}}",
                f"  title = {{{{{title}}}}}",
                f"  year = {{{year}}}",
                f"  doi = {{{doi}}}",
            ]
            if url:
                fields.append(f"  url = {{{url}}}")
            entry = f"@article{{{cite_key},\n" + ",\n".join(fields) + "\n}"
        else:
            fields = [f"  title = {{{{{title}}}}}"]
            if authors:
                fields.append(f"  author = {{{authors}}}")
            if year:
                fields.append(f"  year = {{{year}}}")
            if doi:
                fields.append(f"  doi = {{{doi}}}")
            if url:
                fields.append(f"  howpublished = {{\\url{{{url}}}}}")
            else:
                fields.append(f"  note = {{Source type: {_escape_bibtex_text(source_type)}}}")
            entry = f"@misc{{{cite_key},\n" + ",\n".join(fields) + "\n}"

        entries.append(entry)

    return "\n\n".join(entries) + "\n"


def _inline_md_to_html(text: str) -> str:
    """Convert basic inline Markdown (bold, italic, inline code, links) to safe HTML."""
    escaped = html.escape(text)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", escaped)
    escaped = re.sub(r"\[\^(REF_[\w-]+)\]", r"<sup>[\1]</sup>", escaped)
    return escaped


def markdown_to_html(markdown_text: str, *, font_css: str = "") -> str:
    """Convert a 5-section research Markdown report into clean styled HTML for PDF rendering."""
    lines = markdown_text.splitlines()
    html_parts: list[str] = [
        "<html><head><meta charset='utf-8'><style>",
        font_css,
        'body { font-family: "DejaVu Sans", "Noto Sans", "Segoe UI", "Arial", sans-serif; font-size: 10.5pt; line-height: 1.45; color: #1a1a1a; }',
        "h1 { font-size: 17pt; color: #0f172a; margin-bottom: 10pt; border-bottom: 1pt solid #cbd5e1; padding-bottom: 4pt; }",
        "h2 { font-size: 13.5pt; color: #1e293b; margin-top: 14pt; margin-bottom: 6pt; }",
        "h3 { font-size: 11.5pt; color: #334155; margin-top: 10pt; margin-bottom: 4pt; }",
        "p { margin-top: 0; margin-bottom: 7pt; }",
        "ul { margin-top: 0; margin-bottom: 8pt; padding-left: 16pt; }",
        "li { margin-bottom: 3pt; }",
        "table { width: 100%; border-collapse: collapse; margin: 10pt 0; font-size: 9.5pt; }",
        "th, td { border: 0.5pt solid #94a3b8; padding: 4pt 6pt; text-align: left; }",
        "th { background-color: #f1f5f9; font-weight: bold; }",
        'code { font-family: "DejaVu Sans Mono", monospace; background-color: #f1f5f9; padding: 1pt 3pt; }',
        "</style></head><body>",
    ]

    in_list = False
    in_table = False

    def _close_blocks() -> None:
        nonlocal in_list, in_table
        if in_list:
            html_parts.append("</ul>")
            in_list = False
        if in_table:
            html_parts.append("</tbody></table>")
            in_table = False

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            _close_blocks()
            continue

        # Markdown table row
        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            # Skip separator row |---|---|
            if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
                continue
            if not in_table:
                if in_list:
                    html_parts.append("</ul>")
                    in_list = False
                html_parts.append("<table><thead><tr>")
                for c in cells:
                    html_parts.append(f"<th>{_inline_md_to_html(c)}</th>")
                html_parts.append("</tr></thead><tbody>")
                in_table = True
            else:
                html_parts.append("<tr>")
                for c in cells:
                    html_parts.append(f"<td>{_inline_md_to_html(c)}</td>")
                html_parts.append("</tr>")
            continue

        if in_table:
            _close_blocks()

        if line.startswith("### "):
            _close_blocks()
            html_parts.append(f"<h3>{_inline_md_to_html(line[4:])}</h3>")
        elif line.startswith("## "):
            _close_blocks()
            html_parts.append(f"<h2>{_inline_md_to_html(line[3:])}</h2>")
        elif line.startswith("# "):
            _close_blocks()
            html_parts.append(f"<h1>{_inline_md_to_html(line[2:])}</h1>")
        elif line.startswith(("- ", "* ")):
            if not in_list:
                html_parts.append("<ul>")
                in_list = True
            html_parts.append(f"<li>{_inline_md_to_html(line[2:])}</li>")
        else:
            _close_blocks()
            html_parts.append(f"<p>{_inline_md_to_html(line)}</p>")

    _close_blocks()
    html_parts.append("</body></html>")
    return "\n".join(html_parts)


def render_markdown_to_pdf_bytes(markdown_text: str) -> bytes:
    """Render Markdown text into an A4 PDF byte payload with full Vietnamese UTF-8 font support."""
    resolved_font = _resolve_unicode_font()
    archive: Any = None
    font_css = ""

    if resolved_font is not None:
        family, reg_path, bold_path = resolved_font
        archive = pymupdf.Archive(str(reg_path.parent))
        rules = [
            f'@font-face {{ font-family: "{family}"; src: url("{reg_path.name}"); font-weight: normal; }}'
        ]
        if bold_path is not None:
            rules.append(
                f'@font-face {{ font-family: "{family}"; src: url("{bold_path.name}"); font-weight: bold; }}'
            )
        rules.append(f'body {{ font-family: "{family}", "DejaVu Sans", "Noto Sans", sans-serif; }}')
        font_css = "\n".join(rules)

    html_content = markdown_to_html(markdown_text, font_css=font_css)
    story = pymupdf.Story(html_content, archive=archive) if archive is not None else pymupdf.Story(html_content)
    out_buffer = io.BytesIO()
    writer = pymupdf.DocumentWriter(out_buffer)
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (42, 42, -42, -42)

    more = 1
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()

    writer.close()
    raw_pdf = out_buffer.getvalue()
    # Subset embedded TrueType fonts so Unicode PDFs stay lightweight (~50-80 KB instead of ~1.5 MB)
    try:
        pdf_doc = pymupdf.open(stream=raw_pdf, filetype="pdf")
        try:
            pdf_doc.subset_fonts()
            return bytes(pdf_doc.tobytes(garbage=3, deflate=True))
        finally:
            pdf_doc.close()
    except Exception:
        return raw_pdf
