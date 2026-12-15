"""PDF validation, hashing, text normalization, and PyMuPDF-based extraction."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from pathlib import Path
from statistics import median

import pymupdf

from research_assistant.documents.exceptions import (
    CorruptedPDFError,
    EmptyPDFTextError,
    EncryptedPDFError,
    ExtractionError,
    InvalidPDFError,
)
from research_assistant.documents.models import ExtractedPage, ExtractionResult

PDF_MAGIC_PREFIX = b"%PDF-"
_EXPLICIT_YEAR_RE = re.compile(r"^\d{4}$")
_NUMBERED_HEADING_RE = re.compile(r"^(?:\d+(?:\.\d+)*|[IVX]+)\.\s+\S+")
_CAPTION_RE = re.compile(r"^(?:figure|fig\.|table|algorithm|listing)\s+\d+[:.\s-]", re.IGNORECASE)
_URL_OR_EMAIL_RE = re.compile(r"(?:https?://|www\.|\S+@\S+\.\S+)", re.IGNORECASE)
_PURE_NUMERIC_OR_PUNCT_RE = re.compile(r"^[\d\s.\-–—/:,()]+$")

_GENERIC_TITLES = frozenset(
    {
        "untitled",
        "untitled document",
        "document",
        "microsoft word",
        "latex",
        "none",
        "n/a",
        "unknown",
    }
)


def compute_sha256(content: bytes) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of raw bytes."""
    return hashlib.sha256(content).hexdigest()


def sanitize_filename(filename: str) -> str:
    """Sanitize a user-supplied filename to prevent path traversal and invalid chars."""
    base_name = Path(filename.replace("\\", "/")).name.strip()
    if not base_name or base_name in {".", ".."}:
        raise InvalidPDFError("Filename is missing or invalid.")

    # D13-09: keep letters, marks and digits of every script; everything else becomes "_".
    cleaned = "".join(
        ch if ch in "._-" or unicodedata.category(ch)[0] in "LMN" else "_"
        for ch in unicodedata.normalize("NFC", base_name)
    ).lstrip(".")
    if not cleaned:
        raise InvalidPDFError("Filename is invalid after sanitization.")

    if not cleaned.lower().endswith(".pdf"):
        raise InvalidPDFError("File must have a .pdf extension.")

    stem = cleaned[:-4][:120] or "document"
    while len(stem.encode("utf-8")) > 180:  # file systems limit names in bytes, not characters
        stem = stem[:-1]
    return f"{stem}.pdf"


def validate_pdf_bytes(content: bytes, filename: str, max_size_bytes: int) -> str:
    """Validate PDF filename, size, and magic header; return sanitized filename."""
    safe_name = sanitize_filename(filename)

    if not content:
        raise InvalidPDFError("Uploaded PDF file is empty.")

    if len(content) > max_size_bytes:
        max_mb = max_size_bytes / (1024 * 1024)
        raise InvalidPDFError(f"PDF exceeds maximum allowed size of {max_mb:.1f} MB.")

    if PDF_MAGIC_PREFIX not in content[:1024]:
        raise InvalidPDFError("File does not have a valid PDF signature.")

    return safe_name


def clean_extracted_text(text: str) -> str:
    """Normalize Unicode/ligatures and clean whitespace."""
    if not text:
        return ""

    # NFKC decomposes ligatures (e.g., fi, fl, ff) and normalizes compatibility characters.
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")

    cleaned_lines: list[str] = []
    for line in normalized.split("\n"):
        collapsed = re.sub(r"[ \t]{2,}", " ", line.strip())
        cleaned_lines.append(collapsed)

    joined = "\n".join(cleaned_lines)
    joined = re.sub(r"\n{3,}", "\n\n", joined)
    return joined.strip()


def _clean_metadata_value(value: str | None) -> str | None:
    if not value:
        return None
    stripped = " ".join(unicodedata.normalize("NFKC", value).split()).strip()
    return stripped or None


def _is_generic_title(title: str | None, file_path: Path) -> bool:
    if not title:
        return True
    lowered = title.lower().strip()
    if lowered in _GENERIC_TITLES:
        return True
    if lowered.startswith(("microsoft word -", "powerpoint")):
        return True
    if lowered.endswith((".pdf", ".doc", ".docx", ".tex")):
        return True
    if lowered in {file_path.stem.lower(), file_path.name.lower()}:
        return True
    return False


def _parse_publication_year(metadata: dict[str, str | None]) -> int | None:
    """Extract publication year only from explicit publication-year metadata, never creation/mod dates."""
    for key in ("publication_year", "pub_year", "year"):
        raw = metadata.get(key)
        if not raw:
            continue
        cleaned = raw.strip()
        if _EXPLICIT_YEAR_RE.match(cleaned):
            year = int(cleaned)
            if 1900 <= year <= 2100:
                return year
    return None


def _detect_section_headings(page: pymupdf.Page, doc_title: str | None = None) -> list[str]:
    """Extract likely section headings while filtering captions, URLs, numbers, and bold body text."""
    page_dict = page.get_text("dict")
    spans: list[tuple[str, float, int]] = []

    for block in page_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            line_text_parts: list[str] = []
            max_size = 0.0
            flags = 0
            for span in line.get("spans", []):
                text = span.get("text", "")
                if text.strip():
                    line_text_parts.append(text)
                    max_size = max(max_size, float(span.get("size", 0.0)))
                    flags |= int(span.get("flags", 0))
            line_text = " ".join(unicodedata.normalize("NFKC", "".join(line_text_parts)).split()).strip()
            if line_text:
                spans.append((line_text, max_size, flags))

    if not spans:
        return []

    sizes = [size for _, size, _ in spans if size > 0]
    body_size = median(sizes) if sizes else 0.0
    normalized_title = doc_title.lower().strip() if doc_title else None

    headings: list[str] = []
    seen: set[str] = set()
    for text, size, flags in spans:
        if len(text) < 3 or len(text) > 120:
            continue
        if normalized_title and text.lower() == normalized_title:
            continue
        if _CAPTION_RE.match(text) or _URL_OR_EMAIL_RE.search(text) or _PURE_NUMERIC_OR_PUNCT_RE.match(text):
            continue

        is_larger = body_size > 0 and size >= body_size * 1.15
        is_bold = bool(flags & 16)
        is_numbered = bool(_NUMBERED_HEADING_RE.match(text))

        if not (is_larger or is_bold or is_numbered):
            continue

        # Filter ordinary bold body sentences or inline lead-ins unless larger/numbered.
        if not is_larger and not is_numbered:
            if text.endswith((".", "?", "!")) or len(text.split()) > 8:
                continue
            if ":" in text and len(text.split(":", 1)[1].split()) > 3:
                continue

        if is_numbered and len(text.split()) > 12:
            continue

        key = text.lower()
        if key not in seen:
            seen.add(key)
            headings.append(text)

    return headings


def extract_pdf_content(file_path: Path) -> ExtractionResult:
    """Extract cleaned per-page text, headings, active section context, and metadata."""
    try:
        # Read bytes and close the OS file handle immediately so failed PyMuPDF opens
        # cannot hold a Windows file lock via exception tracebacks during cleanup.
        raw_bytes = file_path.read_bytes()
    except OSError as exc:
        raise CorruptedPDFError("Unable to open PDF; the file could not be read.") from exc

    try:
        doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    except (pymupdf.FileDataError, RuntimeError) as exc:
        raise CorruptedPDFError("Unable to open PDF; the file may be corrupted.") from exc
    except Exception as exc:
        raise ExtractionError("Unexpected error opening PDF file.") from exc

    try:
        if doc.is_encrypted or doc.needs_pass:
            raise EncryptedPDFError("Encrypted or password-protected PDFs are not supported.")

        if doc.page_count <= 0:
            raise CorruptedPDFError("PDF contains no pages.")

        metadata = doc.metadata or {}
        embedded_title = _clean_metadata_value(metadata.get("title"))
        title = None if _is_generic_title(embedded_title, file_path) else embedded_title
        authors = _clean_metadata_value(metadata.get("author"))
        year = _parse_publication_year(metadata)
        raw_cleaned_texts: list[str] = []
        page_headings: list[list[str]] = []
        for idx in range(doc.page_count):
            page = doc.load_page(idx)
            raw_text = page.get_text("text", sort=True) or ""
            raw_cleaned_texts.append(clean_extracted_text(raw_text))
            page_headings.append(_detect_section_headings(page, doc_title=title))

        final_texts = raw_cleaned_texts

        if all(not text.strip() for text in final_texts):
            raise EmptyPDFTextError(
                "PDF contains no extractable text; scanned or image-only PDFs without OCR are not supported."
            )

        pages: list[ExtractedPage] = []
        current_section: str | None = None
        for idx, (text, headings) in enumerate(zip(final_texts, page_headings)):
            active_section = headings[0] if headings else current_section
            if headings:
                current_section = headings[-1]
            pages.append(
                ExtractedPage(
                    page_number=idx + 1,
                    text=text,
                    section_headings=headings,
                    active_section=active_section,
                )
            )

        return ExtractionResult(
            page_count=doc.page_count,
            title=title,
            authors=authors,
            year=year,
            pages=pages,
        )
    except (InvalidPDFError, EncryptedPDFError, EmptyPDFTextError):
        raise
    except (pymupdf.FileDataError, RuntimeError) as exc:
        raise CorruptedPDFError("PDF content is corrupted or unreadable.") from exc
    except Exception as exc:
        raise ExtractionError("Unexpected error during PDF extraction.") from exc
    finally:
        doc.close()
