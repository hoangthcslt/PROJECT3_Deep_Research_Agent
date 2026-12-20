"""
Structured Markdown & Table-Aware Document Chunking (v1.1 — P2).

Pure-CPU module with zero external dependencies beyond the Python stdlib:
- `strip_references_section`: removes References/Bibliography/Acknowledgments in the second half of a doc.
- `parse_markdown_sections`: builds hierarchical `section_path` (H1 > H2 > H3) with atomic `table`/`code`/`prose` blocks.
- `split_table_preserving_header`: splits oversized Markdown tables while repeating the 2-line column header in every chunk.
- `split_prose_recursive`: recursive splitter (`\\n\\n` -> `\\n` -> sentence -> space -> hard slice) with overlap.
- `score_section_priority`: prioritizes Abstract, Results/Experiments/Tables, Method, and Conclusion over Related Work/Appendix.
- `chunk_document_structured`: selects top-priority chunks up to `max_chunks`, restores reading order, and prepends `[Source: Title (Year) | Section: ...]`.
- `extract_structural_preview`: extracts Title + Abstract + Outline Headings + Conclusion excerpt (<= 3,000 chars) for Planner PDF previews.

Rule 1 compatibility (`is_evidence_grounded_in_text`):
The contextual prefix is prepended strictly *before* `raw_body`, so every verbatim quote inside `raw_body`
remains an exact substring of both `chunk.text` and the full document text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# ── Compiled patterns ────────────────────────────────────────────

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*```")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

_REFS_TERMS = (
    r"references|bibliography|acknowledg(?:e)?ments|"
    r"tài liệu tham khảo|lời cảm ơn"
)
_REFS_MD_HEADING_RE = re.compile(
    rf"^#{{1,3}}\s+(?:\d+(?:\.\d+)*\.?\s+|[IVX]+\.?\s+)?(?:{_REFS_TERMS})\b[\s:]*$",
    re.IGNORECASE,
)
_REFS_PLAIN_HEADING_RE = re.compile(
    rf"^(?:\*\*|__)?(?:(?:\d+(?:\.\d+)*|[IVX]+)\.?\s+)?(?:{_REFS_TERMS})(?:\*\*|__)?[\s:]*$",
    re.IGNORECASE,
)

# Standalone academic heading titles (for plain-text pages from read_url without '#')
_KNOWN_PLAIN_HEADINGS_RE = re.compile(
    r"^(?:\d+(?:\.\d+){0,2}\.?\s+)?"
    r"(?:abstract|executive\s+summary|introduction|overview|background|"
    r"related\s+work|literature\s+review|methodology|methods|method|"
    r"system\s+architecture|architecture|approach|proposed\s+\w+|design|"
    r"experiments?|experimental\s+(?:setup|results|evaluation)|"
    r"evaluation|benchmarks?|results?|ablation(?:\s+stud(?:y|ies))?|"
    r"performance(?:\s+evaluation)?|discussion|limitations?|"
    r"future\s+work|conclusions?|appendix|supplementary(?:\s+material)?|"
    r"references|bibliography|acknowledg(?:e)?ments|"
    r"tóm\s+tắt|mở\s+đầu|tổng\s+quan|phương\s+pháp|"
    r"thực\s+nghiệm|kết\s+quả|thảo\s+luận|hạn\s+chế|kết\s+luận|"
    r"tài\s+liệu\s+tham\s+khảo)[\s:]*$",
    re.IGNORECASE,
)

_NUMBERED_PLAIN_HEADING_RE = re.compile(
    r"^(\d+(?:\.\d+){0,2})\.?\s+([A-ZÀ-Ỹ][^\n?!;]{1,72})$"
)

# Section scoring keywords (checked on leaf heading first, then full path)
_SCORE_RULES: tuple[tuple[int, tuple[str, ...]], ...] = (
    (100, ("abstract", "executive summary", "tóm tắt")),
    (
        95,
        (
            "experiment",
            "result",
            "evaluation",
            "benchmark",
            "ablation",
            "performance",
            "kết quả",
            "thực nghiệm",
        ),
    ),
    (
        85,
        (
            "method",
            "architecture",
            "approach",
            "design",
            "proposed",
            "phương pháp",
        ),
    ),
    (
        80,
        (
            "conclusion",
            "limitation",
            "discussion",
            "future work",
            "kết luận",
            "hạn chế",
        ),
    ),
    (65, ("introduction", "overview", "mở đầu")),
    (45, ("related work", "background", "literature", "tổng quan")),
    (30, ("appendix", "supplementary")),
)

_ABSTRACT_TITLE_RE = re.compile(r"\b(?:abstract|executive\s+summary|tóm\s+tắt)\b", re.IGNORECASE)
_CONCLUSION_TITLE_RE = re.compile(r"\b(?:conclusions?|kết\s+luận)\b", re.IGNORECASE)
_SKIP_OUTLINE_RE = re.compile(
    rf"^(?:\d+(?:\.\d+)*\.?\s+)?(?:{_REFS_TERMS})$",
    re.IGNORECASE,
)


@dataclass
class DocumentSection:
    """A logical section extracted from Markdown or lightly structured plain text."""

    level: int
    title: str
    section_path: str
    blocks: list[tuple[str, str]] = field(default_factory=list)  # (kind: table|code|prose, text)


@dataclass(frozen=True)
class StructuredChunk:
    """A context-prefixed, priority-scored chunk ready for embedding and Qdrant storage."""

    text: str
    raw_body: str
    section_path: str
    priority: int
    original_index: int
    has_table: bool


def _is_table_separator(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped and "|" in stripped and _TABLE_SEP_RE.match(stripped))


def _is_table_row(line: str) -> bool:
    stripped = line.strip()
    if not stripped or "|" not in stripped:
        return False
    return stripped.count("|") >= 2


def _strip_bold_markers(text: str) -> str:
    cleaned = text.strip()
    if (cleaned.startswith("**") and cleaned.endswith("**")) or (
        cleaned.startswith("__") and cleaned.endswith("__")
    ):
        cleaned = cleaned[2:-2].strip()
    return cleaned


def _detect_plain_heading(
    line: str,
    prev_blank: bool,
    next_line: str,
) -> tuple[int, str] | None:
    """
    Detect headings in plain text (without `#`) such as `1. Introduction`, `2.1 Setup`, `Results`.
    Conservative to avoid false positives on numbered prose sentences or list items.
    """
    stripped = _strip_bold_markers(line)
    if not stripped or len(stripped) > 85:
        return None
    if stripped.startswith(("|", "-", "*", ">", "`")):
        return None
    if stripped.endswith((",", ";")):
        return None

    # Pattern 1: known academic section title (with optional numbering)
    if _KNOWN_PLAIN_HEADINGS_RE.match(stripped):
        num_match = re.match(r"^(\d+(?:\.\d+){0,2})\.?\s+", stripped)
        if num_match:
            level = min(3, num_match.group(1).count(".") + 1)
        else:
            level = 2
        return level, stripped.rstrip(":")

    # Pattern 2: numbered heading like "1. Introduction" / "4.2 Ablation Study"
    if not prev_blank:
        return None
    m = _NUMBERED_PLAIN_HEADING_RE.match(stripped)
    if not m:
        return None
    number_part, title_part = m.group(1), m.group(2).strip()
    if title_part.endswith("."):
        return None
    words = title_part.split()
    if len(words) > 8:
        return None
    # Guard against numbered lists ("1. Item A\n2. Item B")
    next_stripped = next_line.strip()
    if next_stripped and re.match(r"^\d+\.\s+", next_stripped):
        return None
    level = min(3, number_part.count(".") + 1)
    return level, f"{number_part}. {title_part}" if "." not in number_part else f"{number_part} {title_part}"


def strip_references_section(text: str) -> str:
    """
    Remove trailing References / Bibliography / Acknowledgments sections when they
    appear as a heading in the second half of the document.

    Leaves references in the first half untouched (e.g., Table of Contents or prose mentions).
    """
    if not text or not text.strip():
        return text

    half_offset = len(text) * 0.5
    lines = text.splitlines(keepends=True)
    offset = 0
    in_code_block = False

    for line in lines:
        raw_no_nl = line.rstrip("\r\n")
        if _FENCE_RE.match(raw_no_nl):
            in_code_block = not in_code_block
            offset += len(line)
            continue

        if not in_code_block and offset >= half_offset:
            stripped = raw_no_nl.strip()
            if stripped and (
                _REFS_MD_HEADING_RE.match(stripped) or _REFS_PLAIN_HEADING_RE.match(stripped)
            ):
                return text[:offset].rstrip()

        offset += len(line)

    return text


def parse_markdown_sections(text: str) -> list[DocumentSection]:
    """
    Parse Markdown (or lightly structured plain text) into hierarchical sections
    with atomic `table`, `code`, and `prose` blocks.
    """
    if not text or not text.strip():
        return []

    lines = text.splitlines()
    n = len(lines)
    sections: list[DocumentSection] = []
    heading_stack: list[tuple[int, str]] = []
    current_section: DocumentSection | None = None

    prose_buffer: list[str] = []

    def _ensure_section() -> DocumentSection:
        nonlocal current_section
        if current_section is None:
            current_section = DocumentSection(level=0, title="", section_path="", blocks=[])
            sections.append(current_section)
        return current_section

    def _flush_prose() -> None:
        nonlocal prose_buffer
        if prose_buffer:
            paragraph = "\n".join(prose_buffer).strip()
            if paragraph:
                _ensure_section().blocks.append(("prose", paragraph))
            prose_buffer = []

    def _open_heading(level: int, title: str) -> None:
        nonlocal current_section
        _flush_prose()
        clean_title = title.strip()
        while heading_stack and heading_stack[-1][0] >= level:
            heading_stack.pop()
        heading_stack.append((level, clean_title))
        section_path = " > ".join(t for _, t in heading_stack)
        current_section = DocumentSection(
            level=level,
            title=clean_title,
            section_path=section_path,
            blocks=[],
        )
        sections.append(current_section)

    i = 0
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Blank line ends the current prose paragraph
        if not stripped:
            _flush_prose()
            i += 1
            continue

        # 1. Fenced code block (atomic — `#` inside code must not trigger headings)
        if _FENCE_RE.match(line):
            _flush_prose()
            code_lines = [line]
            i += 1
            while i < n:
                code_lines.append(lines[i])
                if _FENCE_RE.match(lines[i]):
                    i += 1
                    break
                i += 1
            _ensure_section().blocks.append(("code", "\n".join(code_lines).strip()))
            continue

        # 2. Markdown heading (#, ##, ###, ...)
        md_match = _MD_HEADING_RE.match(line)
        if md_match:
            level = len(md_match.group(1))
            title = md_match.group(2).strip()
            _open_heading(level, title)
            i += 1
            continue

        # 3. Markdown table (at least 2 consecutive pipe rows, or header + separator row)
        if _is_table_row(line) and i + 1 < n and (
            _is_table_separator(lines[i + 1]) or _is_table_row(lines[i + 1])
        ):
            _flush_prose()
            table_lines = [line]
            i += 1
            while i < n and lines[i].strip() and (
                _is_table_row(lines[i]) or _is_table_separator(lines[i])
            ):
                table_lines.append(lines[i])
                i += 1
            _ensure_section().blocks.append(("table", "\n".join(table_lines).strip()))
            continue

        # 4. Plain-text academic heading (for read_url outputs without '#')
        prev_blank = (i == 0) or (not lines[i - 1].strip())
        next_line = lines[i + 1] if i + 1 < n else ""
        plain_heading = _detect_plain_heading(line, prev_blank=prev_blank, next_line=next_line)
        if plain_heading is not None:
            level, title = plain_heading
            _open_heading(level, title)
            i += 1
            continue

        # 5. Regular prose line
        prose_buffer.append(line)
        i += 1

    _flush_prose()
    return sections


def split_table_preserving_header(table_text: str, max_chars: int) -> list[str]:
    """
    Keep a Markdown table intact when `len(table_text) <= max_chars`.
    Otherwise split by row boundary while repeating the 2-line column header
    (`| Col1 | Col2 |` + `| --- | --- |`) at the start of every sub-table chunk.
    """
    cleaned = table_text.strip()
    if not cleaned:
        return []
    max_chars = max(1, max_chars)
    if len(cleaned) <= max_chars:
        return [cleaned]

    lines = [ln for ln in cleaned.splitlines() if ln.strip()]
    if len(lines) < 2:
        return [cleaned]

    has_header = _is_table_separator(lines[1])
    header_lines = lines[:2] if has_header else []
    data_rows = lines[2:] if has_header else lines

    if not data_rows:
        return [cleaned]

    header_prefix = "\n".join(header_lines)
    chunks: list[str] = []
    current_lines: list[str] = list(header_lines)
    current_data_count = 0

    for row in data_rows:
        candidate_len = (
            len(row)
            if not current_lines
            else sum(len(x) + 1 for x in current_lines) + len(row)
        )
        if current_data_count > 0 and candidate_len > max_chars:
            chunks.append("\n".join(current_lines))
            current_lines = [*header_lines, row] if header_prefix else [row]
            current_data_count = 1
        else:
            current_lines.append(row)
            current_data_count += 1

    if current_data_count > 0:
        chunks.append("\n".join(current_lines))

    return chunks


def _tail_overlap(text: str, overlap: int) -> str:
    """Return up to `overlap` trailing characters snapped forward to a word boundary."""
    if overlap <= 0 or not text:
        return ""
    if len(text) <= overlap:
        return text
    snippet = text[-overlap:]
    space_idx = snippet.find(" ")
    if space_idx != -1 and space_idx < len(snippet) - 1:
        snippet = snippet[space_idx + 1 :]
    return snippet.strip()


def _split_segment_recursive(text: str, max_chars: int, sep_index: int = 0) -> list[str]:
    """Recursively break text into pieces each `<= max_chars` (hard slice only as last resort)."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    separators = ("\n\n", "\n", "sentence", " ")
    if sep_index >= len(separators):
        return [cleaned[i : i + max_chars] for i in range(0, len(cleaned), max_chars)]

    sep = separators[sep_index]
    if sep == "sentence":
        raw_parts = _SENTENCE_SPLIT_RE.split(cleaned)
        joiner = " "
    else:
        raw_parts = cleaned.split(sep)
        joiner = sep

    parts = [p.strip() for p in raw_parts if p and p.strip()]
    if len(parts) <= 1:
        return _split_segment_recursive(cleaned, max_chars, sep_index + 1)

    pieces: list[str] = []
    current = ""
    for part in parts:
        if len(part) > max_chars:
            if current:
                pieces.append(current)
                current = ""
            pieces.extend(_split_segment_recursive(part, max_chars, sep_index + 1))
            continue

        candidate = f"{current}{joiner}{part}" if current else part
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                pieces.append(current)
            current = part

    if current:
        pieces.append(current)
    return pieces


def split_prose_recursive(text: str, chunk_size: int, overlap: int) -> list[str]:
    """
    Split prose recursively by priority: `\\n\\n` -> `\\n` -> sentence -> space -> hard slice,
    preserving readable overlap between adjacent chunks.
    """
    cleaned = text.strip()
    if not cleaned:
        return []
    chunk_size = max(1, chunk_size)
    overlap = max(0, min(overlap, chunk_size - 1))

    if len(cleaned) <= chunk_size:
        return [cleaned]

    pieces = _split_segment_recursive(cleaned, max_chars=chunk_size, sep_index=0)
    if overlap == 0 or len(pieces) <= 1:
        return pieces

    chunks: list[str] = [pieces[0]]
    for piece in pieces[1:]:
        tail = _tail_overlap(chunks[-1], overlap)
        if tail and not piece.startswith(tail) and len(tail) + 1 + len(piece) <= chunk_size:
            chunks.append(f"{tail} {piece}")
        else:
            chunks.append(piece)
    return chunks


def _match_priority_keywords(text: str) -> int | None:
    lowered = text.lower()
    for score, keywords in _SCORE_RULES:
        if any(kw in lowered for kw in keywords):
            return score
    return None


def _is_section_like_heading(heading: str) -> bool:
    """Return True if a top-level heading looks like a section name (e.g. `4. Experiments`), not a paper title."""
    cleaned = heading.strip()
    if not cleaned:
        return False
    if re.match(r"^\d+(?:\.\d+)*\.?\s+", cleaned):
        return True
    return bool(_KNOWN_PLAIN_HEADINGS_RE.match(cleaned))


def score_section_priority(section_path: str, has_table: bool = False, chunk_index: int = 0) -> int:
    """
    Heuristic priority score (0-100) for retaining the most informative sections
    of long scientific papers when capped by `max_chunks`.

    Checks the leaf heading first, then intermediate sub-headings; ignores a
    non-section root H1 paper title (e.g. `A Benchmark Study of RAG`) so
    unrelated child sections do not inherit inflated priority scores.
    """
    _ = chunk_index  # Tie-breaking uses `original_index` in `chunk_document_structured`.
    parts = [p.strip() for p in section_path.split(">") if p.strip()]
    leaf = parts[-1] if parts else section_path

    # Ancestor candidates excluding a likely document H1 title at parts[0]
    ancestors: list[str] = []
    if len(parts) > 1:
        ancestors.extend(reversed(parts[1:-1]))
        if _is_section_like_heading(parts[0]):
            ancestors.append(parts[0])

    leaf_score = _match_priority_keywords(leaf) if leaf else None
    ancestor_score: int | None = None
    for anc in ancestors:
        matched = _match_priority_keywords(anc)
        if matched is not None:
            ancestor_score = matched
            break

    if leaf_score == 100 or (leaf_score is None and ancestor_score == 100):
        return 100
    if has_table:
        return 95
    if leaf_score is not None:
        return leaf_score
    if ancestor_score is not None:
        return ancestor_score
    return 60


def format_context_prefix(title: str = "", year: int | None = None, section_path: str = "") -> str:
    """Format `[Source: <Title> (<Year>) | Section: <section_path>]`, omitting empty parts."""
    clean_title = title.strip()
    clean_section = section_path.strip()

    source_part = ""
    if clean_title and year is not None:
        source_part = f"Source: {clean_title} ({year})"
    elif clean_title:
        source_part = f"Source: {clean_title}"
    elif year is not None:
        source_part = f"Source: ({year})"

    segments: list[str] = []
    if source_part:
        segments.append(source_part)
    if clean_section:
        segments.append(f"Section: {clean_section}")

    if not segments:
        return ""
    return f"[{' | '.join(segments)}]"


def _split_code_block(code_text: str, max_chars: int) -> list[str]:
    """Keep fenced code blocks intact when they fit; otherwise split on line boundaries."""
    cleaned = code_text.strip()
    if len(cleaned) <= max_chars:
        return [cleaned]
    lines = cleaned.splitlines()
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for line in lines:
        add_len = len(line) + (1 if current else 0)
        if current and current_len + add_len > max_chars:
            chunks.append("\n".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += add_len
    if current:
        chunks.append("\n".join(current))
    return chunks


def chunk_document_structured(
    content: str,
    *,
    title: str = "",
    year: int | None = None,
    chunk_size: int = 2400,
    chunk_overlap: int = 200,
    max_chunks: int = 6,
    strip_refs: bool = True,
) -> list[StructuredChunk]:
    """
    Split a document into structure-aware, context-prefixed chunks.

    When more than `max_chunks` chunks are produced, keeps the highest-priority chunks
    (breaking ties by `original_index`) and returns them sorted back into reading order.
    """
    if not content or not content.strip():
        return []

    chunk_size = max(1, chunk_size)
    max_chunks = max(1, max_chunks)

    prepared = strip_references_section(content) if strip_refs else content
    sections = parse_markdown_sections(prepared)
    if not sections:
        return []

    candidates: list[StructuredChunk] = []
    original_index = 0

    def _emit_chunk(raw_body: str, section_path: str, has_table: bool) -> None:
        nonlocal original_index
        body = raw_body.strip()
        if not body:
            return
        prefix = format_context_prefix(title=title, year=year, section_path=section_path)
        full_text = f"{prefix}\n{body}" if prefix else body
        priority = score_section_priority(section_path, has_table=has_table, chunk_index=original_index)
        candidates.append(
            StructuredChunk(
                text=full_text,
                raw_body=body,
                section_path=section_path,
                priority=priority,
                original_index=original_index,
                has_table=has_table,
            )
        )
        original_index += 1

    for section in sections:
        if not section.blocks:
            continue

        buffer_parts: list[str] = []
        buffer_len = 0
        buffer_has_table = False

        def _flush_buffer(sec_path: str = section.section_path) -> None:
            nonlocal buffer_parts, buffer_len, buffer_has_table
            if buffer_parts:
                _emit_chunk("\n\n".join(buffer_parts), sec_path, buffer_has_table)
                buffer_parts = []
                buffer_len = 0
                buffer_has_table = False

        for kind, block_text in section.blocks:
            block_clean = block_text.strip()
            if not block_clean:
                continue

            if kind == "table":
                # Keep table isolated if adding it would overflow current buffer
                if buffer_parts and buffer_len + 2 + len(block_clean) > chunk_size:
                    _flush_buffer()
                if len(block_clean) > chunk_size:
                    _flush_buffer()
                    for sub_table in split_table_preserving_header(block_clean, max_chars=chunk_size):
                        _emit_chunk(sub_table, section.section_path, has_table=True)
                else:
                    buffer_parts.append(block_clean)
                    buffer_len += len(block_clean) + (2 if len(buffer_parts) > 1 else 0)
                    buffer_has_table = True
                continue

            if kind == "code":
                if buffer_parts and buffer_len + 2 + len(block_clean) > chunk_size:
                    _flush_buffer()
                if len(block_clean) > chunk_size:
                    _flush_buffer()
                    for sub_code in _split_code_block(block_clean, max_chars=chunk_size):
                        _emit_chunk(sub_code, section.section_path, has_table=False)
                else:
                    buffer_parts.append(block_clean)
                    buffer_len += len(block_clean) + (2 if len(buffer_parts) > 1 else 0)
                continue

            # Prose block
            if len(block_clean) > chunk_size:
                _flush_buffer()
                for sub_prose in split_prose_recursive(block_clean, chunk_size=chunk_size, overlap=chunk_overlap):
                    _emit_chunk(sub_prose, section.section_path, has_table=False)
            elif buffer_parts and buffer_len + 2 + len(block_clean) > chunk_size:
                _flush_buffer()
                buffer_parts.append(block_clean)
                buffer_len = len(block_clean)
            else:
                buffer_parts.append(block_clean)
                buffer_len += len(block_clean) + (2 if len(buffer_parts) > 1 else 0)

        _flush_buffer()

    if len(candidates) <= max_chunks:
        return candidates

    # Select top priority chunks, breaking ties by reading order, then restore reading order.
    top_chunks = sorted(candidates, key=lambda c: (-c.priority, c.original_index))[:max_chunks]
    return sorted(top_chunks, key=lambda c: c.original_index)


def _truncate_text(text: str, max_chars: int) -> str:
    cleaned = text.strip()
    if max_chars <= 0:
        return ""
    if len(cleaned) <= max_chars:
        return cleaned
    if max_chars <= 3:
        return cleaned[:max_chars]
    cut = cleaned[: max_chars - 3]
    last_space = cut.rfind(" ")
    if last_space > int((max_chars - 3) * 0.7):
        cut = cut[:last_space]
    return cut.rstrip() + "..."


def _first_paragraphs(blocks: list[tuple[str, str]], max_chars: int) -> str:
    prose_texts = [t.strip() for k, t in blocks if k == "prose" and t.strip()]
    if not prose_texts:
        prose_texts = [t.strip() for _, t in blocks if t.strip()]
    if not prose_texts:
        return ""
    collected: list[str] = []
    used = 0
    for para in prose_texts:
        add_len = len(para) + (2 if collected else 0)
        if collected and used + add_len > max_chars:
            break
        collected.append(para)
        used += add_len
        if used >= max_chars:
            break
    return _truncate_text("\n\n".join(collected), max_chars)


def extract_structural_preview(text: str, max_chars: int = 3000) -> str:
    """
    Build a concise structural skeleton (<= `max_chars`) of a long PDF for Planner:
    Title + full Abstract + main Outline headings (`#`/`##`) + Conclusion excerpt.
    Falls back to head + tail when the document lacks recognizable headings.
    """
    if not text or not text.strip():
        return ""
    max_chars = max(100, max_chars)

    cleaned = strip_references_section(text).strip()
    sections = parse_markdown_sections(cleaned)

    # Extract title
    title = ""
    for sec in sections:
        if sec.level == 1 and sec.title:
            title = sec.title
            break
    if not title:
        for raw_line in cleaned.splitlines():
            ln = raw_line.strip().lstrip("#").strip()
            if ln and len(ln) <= 200:
                title = ln
                break

    # Extract Abstract and Conclusion sections
    abstract_sec: DocumentSection | None = None
    conclusion_sec: DocumentSection | None = None
    outline_items: list[str] = []

    for sec in sections:
        if not sec.title:
            continue
        if abstract_sec is None and _ABSTRACT_TITLE_RE.search(sec.title):
            abstract_sec = sec
        elif conclusion_sec is None and _CONCLUSION_TITLE_RE.search(sec.title):
            conclusion_sec = sec

        if sec.level in (1, 2) and not _SKIP_OUTLINE_RE.match(sec.title):
            if sec.title != title:
                prefix = "  - " if sec.level == 2 else "- "
                outline_items.append(f"{prefix}{sec.title}")

    has_structure = bool(abstract_sec or conclusion_sec or len(outline_items) >= 2)
    if not has_structure:
        if len(cleaned) <= max_chars:
            return cleaned
        marker = "\n\n[...]\n\n"
        head_budget = int((max_chars - len(marker)) * 0.65)
        tail_budget = max_chars - len(marker) - head_budget
        return f"{cleaned[:head_budget].rstrip()}{marker}{cleaned[-tail_budget:].lstrip()}"

    parts: list[str] = []
    remaining = max_chars

    def _append_part(part: str) -> None:
        nonlocal remaining
        sep_len = 2 if parts else 0
        if not part or remaining <= sep_len:
            return
        if len(part) + sep_len > remaining:
            part = _truncate_text(part, remaining - sep_len)
        if part:
            parts.append(part)
            remaining -= len(part) + sep_len

    # 1. Title
    if title:
        _append_part(f"# {_truncate_text(title, min(220, remaining))}")

    # Reserve reasonable shares so Abstract doesn't crowd out Outline & Conclusion
    outline_text = ""
    if outline_items:
        outline_body = "\n".join(outline_items)
        outline_budget = min(len(outline_body) + 20, max(250, int(max_chars * 0.25)))
        outline_text = f"## Outline\n{_truncate_text(outline_body, outline_budget - 12)}"

    conclusion_reserve = 0
    if conclusion_sec and conclusion_sec.blocks:
        conclusion_reserve = max(250, int(max_chars * 0.22))

    # 2. Full Abstract (capped softly so Outline & Conclusion still fit)
    if abstract_sec and abstract_sec.blocks:
        sep_overhead = 2 if parts else 0
        reserved = (len(outline_text) + 2 if outline_text else 0) + (
            conclusion_reserve + 2 if conclusion_reserve else 0
        )
        abstract_budget = max(
            int(max_chars * 0.35),
            remaining - sep_overhead - reserved - 15,
        )
        abstract_body = _first_paragraphs(abstract_sec.blocks, max_chars=abstract_budget)
        if abstract_body:
            _append_part(f"## Abstract\n{abstract_body}")

    # 3. Main Outline Headings
    if outline_text:
        _append_part(outline_text)

    # 4. Conclusion excerpt
    if conclusion_sec and conclusion_sec.blocks:
        sep_overhead = 2 if parts else 0
        conc_budget = remaining - sep_overhead - 16
        if conc_budget > 40:
            conc_body = _first_paragraphs(conclusion_sec.blocks, max_chars=conc_budget)
            if conc_body:
                _append_part(f"## Conclusion\n{conc_body}")

    return "\n\n".join(parts)[:max_chars]
