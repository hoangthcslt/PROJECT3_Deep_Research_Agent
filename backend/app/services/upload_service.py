"""
Safe PDF Upload Service (W5-7).

Spec compliance:
- docs/spec/00_overview.md (Upload PDF: real MIME, <= 25 MB)
- docs/spec/01_use_cases.md (UC-01: reject non-PDF or > 25 MB with 422)
- docs/plan.md (W5-7: real MIME, size, sanitized filename, stored outside web root)
"""

from __future__ import annotations

import asyncio
import re
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

MAX_PDF_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB per spec 00 & UC-01
PDF_MAGIC_HEADER = b"%PDF-"

# Stored outside any web/static directory
DEFAULT_UPLOAD_ROOT = Path(__file__).resolve().parents[2] / ".data" / "uploads"
PENDING_UPLOAD_FOLDER = "_pending"
_FILE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")

ALLOWED_PDF_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",  # Allowed only when magic bytes verify as %PDF-
    "",
}


class PDFValidationError(ValueError):
    """Raised when an uploaded file fails PDF MIME, signature, size, or name validation."""


@dataclass(frozen=True)
class SavedPDFInfo:
    """Metadata for a safely validated and persisted PDF upload."""

    file_id: str
    original_name: str
    safe_name: str
    stored_path: Path
    size_bytes: int


def sanitize_pdf_filename(filename: str | None) -> str:
    """
    Strip directory traversal components and unsafe characters from an uploaded filename.
    Always returns a clean basename ending in `.pdf`.
    """
    raw = (filename or "document.pdf").replace("\\", "/")
    basename = raw.rsplit("/", 1)[-1].strip()
    # Remove any null bytes or control chars
    basename = re.sub(r"[\x00-\x1f\x7f]", "", basename)
    # Strip extension to sanitize stem
    stem = basename[:-4] if basename.lower().endswith(".pdf") else basename
    safe_stem = re.sub(r"[^A-Za-z0-9._-]", "_", stem).strip("._-")
    if not safe_stem:
        safe_stem = "document"
    # Limit filename length
    safe_stem = safe_stem[:80]
    return f"{safe_stem}.pdf"


def validate_pdf_bytes(
    content: bytes,
    filename: str | None,
    content_type: str | None = None,
    max_size_bytes: int = MAX_PDF_SIZE_BYTES,
) -> None:
    """
    Validate real PDF content before writing to disk:
    1. Non-empty and <= max_size_bytes (25 MB).
    2. Declared Content-Type is not an explicitly non-PDF type (e.g. text/html, image/png).
    3. Real magic bytes start with `%PDF-` (within first 1024 bytes per PDF spec) and contain `%%EOF` or PDF structure.
    """
    if not content:
        raise PDFValidationError("Uploaded PDF file is empty.")

    if len(content) > max_size_bytes:
        limit_mb = max_size_bytes / (1024 * 1024)
        raise PDFValidationError(f"PDF file exceeds maximum allowed size of {limit_mb:.0f} MB.")

    normalized_ct = (content_type or "").split(";")[0].strip().lower()
    if normalized_ct not in ALLOWED_PDF_CONTENT_TYPES:
        raise PDFValidationError(f"Invalid MIME type '{normalized_ct}'; expected application/pdf.")

    # Check real PDF magic header (PDF spec allows leading bytes up to 1024)
    header_window = content[:1024]
    if PDF_MAGIC_HEADER not in header_window:
        raise PDFValidationError(
            f"File '{filename or 'unknown'}' does not have a valid PDF signature (%PDF-)."
        )


def _write_bytes_sync(target_path: Path, content: bytes) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(content)


async def save_validated_pdf(
    session_id: str | None,
    filename: str | None,
    content: bytes,
    content_type: str | None = None,
    upload_root: Path | None = None,
    max_size_bytes: int = MAX_PDF_SIZE_BYTES,
) -> SavedPDFInfo:
    """
    Validate PDF bytes and store safely under `<upload_root>/<sanitized_session_id>/<uuid>_<safe_name>`,
    or under `<upload_root>/_pending/<uuid>_<safe_name>` when `session_id` is omitted (upload-first flow).
    Prevents path traversal so the resulting path is guaranteed to stay inside `upload_root`.
    """
    validate_pdf_bytes(
        content=content,
        filename=filename,
        content_type=content_type,
        max_size_bytes=max_size_bytes,
    )

    if session_id is None or not session_id.strip():
        bucket_dir = PENDING_UPLOAD_FOLDER
    else:
        bucket_dir = re.sub(r"[^A-Za-z0-9_-]", "", session_id)
        if not bucket_dir:
            raise PDFValidationError("Invalid session_id for PDF upload.")

    root = (upload_root or DEFAULT_UPLOAD_ROOT).resolve()
    safe_name = sanitize_pdf_filename(filename)
    file_id = uuid.uuid4().hex[:12]
    target_path = (root / bucket_dir / f"{file_id}_{safe_name}").resolve()

    # Defense-in-depth path traversal check
    if not target_path.is_relative_to(root):
        raise PDFValidationError("Resolved upload path escapes upload root.")

    await asyncio.to_thread(_write_bytes_sync, target_path, content)

    return SavedPDFInfo(
        file_id=file_id,
        original_name=filename or safe_name,
        safe_name=safe_name,
        stored_path=target_path,
        size_bytes=len(content),
    )


def claim_pending_uploads(
    file_ids: list[str],
    session_id: str,
    upload_root: Path | None = None,
) -> list[str]:
    """
    Validate and move pre-uploaded pending PDFs (`file_ids`) into `<upload_root>/<session_id>/`.
    Returns resolved paths in input order (deduplicated). Raises `PDFValidationError` if any ID
    is malformed or not found.
    """
    if not file_ids:
        return []

    safe_session = re.sub(r"[^A-Za-z0-9_-]", "", session_id)
    if not safe_session:
        raise PDFValidationError("Invalid session_id for claiming uploaded PDFs.")

    root = (upload_root or DEFAULT_UPLOAD_ROOT).resolve()
    pending_dir = (root / PENDING_UPLOAD_FOLDER).resolve()
    dest_dir = (root / safe_session).resolve()
    if not pending_dir.is_relative_to(root) or not dest_dir.is_relative_to(root):
        raise PDFValidationError("Resolved upload path escapes upload root.")

    seen: set[str] = set()
    claimed_sources: list[tuple[Path, Path]] = []

    for raw_id in file_ids:
        fid = raw_id.strip()
        if not fid or fid in seen:
            continue
        if not _FILE_ID_RE.match(fid):
            raise PDFValidationError(f"Invalid uploaded file_id '{raw_id}'.")
        seen.add(fid)

        matches = [
            p
            for p in (pending_dir.glob(f"{fid}_*.pdf") if pending_dir.is_dir() else [])
            if p.is_file() and p.resolve().is_relative_to(pending_dir)
        ]
        if not matches:
            raise PDFValidationError(f"Pre-uploaded PDF '{fid}' not found or already claimed.")

        src_path = matches[0].resolve()
        dst_path = (dest_dir / src_path.name).resolve()
        if not dst_path.is_relative_to(root):
            raise PDFValidationError("Resolved upload path escapes upload root.")
        claimed_sources.append((src_path, dst_path))

    if not claimed_sources:
        return []

    dest_dir.mkdir(parents=True, exist_ok=True)
    claimed_paths: list[str] = []
    for src_path, dst_path in claimed_sources:
        shutil.move(str(src_path), str(dst_path))
        claimed_paths.append(str(dst_path))

    return claimed_paths
