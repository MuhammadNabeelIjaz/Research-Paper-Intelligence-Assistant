"""PDF validation, hashing, text normalization, and PyMuPDF-based extraction."""

from __future__ import annotations

import hashlib
import math
import logging
import os
import re
import unicodedata
from collections import Counter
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
from research_assistant.documents import metadata as page_metadata
from research_assistant.documents.models import ExtractedPage, ExtractionResult

PDF_MAGIC_PREFIX = b"%PDF-"
# D13-13: files that open with another format's signature are not accepted, even with %PDF- further in.
_FOREIGN_PREFIXES = (b"PK\x03\x04", b"MZ", b"\x7fELF", b"\x89PNG", b"GIF8", b"\xff\xd8\xff")
_EXPLICIT_YEAR_RE = re.compile(r"^\d{4}$")
_NUMBERED_HEADING_RE = re.compile(r"^(?:\d+(?:\.\d+)*|[IVX]+)\.\s+\S+")
_DEHYPHENATE_RE = re.compile(r"(?<!-)\b([A-Za-z]{2,})-\n[ \t]*([a-z]{2,})")
_COMPOUND_LINEBREAK_RE = re.compile(r"(?<=-)([A-Za-z]{2,})-\n[ \t]*([a-z]{2,})")
_CAPTION_RE = re.compile(r"^(?:figure|fig\.|table|algorithm|listing)\s+\d+[:.\s-]", re.IGNORECASE)
_URL_OR_EMAIL_RE = re.compile(r"(?:https?://|www\.|\S+@\S+\.\S+)", re.IGNORECASE)
_PURE_NUMERIC_OR_PUNCT_RE = re.compile(r"^[\d\s.\-–—/:,()]+$")
_ARXIV_STAMP_RE = re.compile(r"^arxiv:\s*\d", re.IGNORECASE)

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
_PROTECTED_HEADINGS = frozenset(
    {
        "abstract",
        "introduction",
        "background",
        "methods",
        "methodology",
        "results",
        "discussion",
        "conclusion",
        "conclusions",
        "references",
        "acknowledgments",
        "acknowledgements",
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

    if PDF_MAGIC_PREFIX not in content[:1024] or content.startswith(_FOREIGN_PREFIXES):
        raise InvalidPDFError("File does not have a valid PDF signature.")

    return safe_name


logger = logging.getLogger(__name__)

# D13-08: compounds with these first words keep their hyphen, unless the second part forms one word.
_HYPHEN_PREFIXES: dict[str, frozenset[str]] = {
    "self": frozenset({"hood", "ish", "ishly", "ishness", "less", "lessly", "lessness", "same"}),
    "well": frozenset({"ness"}),
}
_WORD_RE = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)*")
_MAX_TABLE_DRAWINGS = 2000


def _document_words(page_texts: list[str]) -> frozenset[str]:
    """Words the document writes within a line, used to decide whether a line-end hyphen is real."""
    return frozenset(
        word.lower() for text in page_texts for word in _WORD_RE.findall(unicodedata.normalize("NFKC", text))
    )


def _join_line_break(match: re.Match[str], words: frozenset[str]) -> str:
    first, second = match.group(1), match.group(2)
    joined, hyphenated = first + second, f"{first}-{second}"
    if joined.lower() in words:
        return joined
    exceptions = _HYPHEN_PREFIXES.get(first.lower())
    if hyphenated.lower() in words or (exceptions is not None and second.lower() not in exceptions):
        return hyphenated
    return joined


def _has_ruled_grid(drawings: list) -> bool:
    """Cheap test for at least three vertical and three horizontal rules, the least a 2x2 grid needs.

    Table detection takes a few tenths of a second per page, so figure and underline pages are skipped.
    """
    xs: set[int] = set()
    ys: set[int] = set()
    for drawing in drawings:
        for item in drawing.get("items", []):
            if item[0] == "l":
                (x0, y0), (x1, y1) = item[1], item[2]
                if abs(x0 - x1) < 1:
                    xs.add(round(x0))
                if abs(y0 - y1) < 1:
                    ys.add(round(y0))
            elif item[0] == "re":
                x0, y0, x1, y1 = item[1]
                xs.update((round(x0), round(x1)))
                ys.update((round(y0), round(y1)))
    return len(xs) >= 3 and len(ys) >= 3


def _mark_empty_cells(page: pymupdf.Page, text: str) -> str:
    """D13-10: write "-" for an empty cell so later values do not appear to move one column left.

    Only ruled tables are examined, and only a line that is exactly the row's filled cells is changed.
    """
    drawings = page.get_cdrawings()
    if len(drawings) > _MAX_TABLE_DRAWINGS or not _has_ruled_grid(drawings):
        return text
    try:
        rows = [row for table in page.find_tables().tables for row in table.extract()]
    except Exception:  # table detection is optional; the plain text is still usable
        logger.warning("Table detection failed on page %d", page.number + 1, exc_info=True)
        return text

    lines = text.split("\n")
    for row in rows:
        if any(cell is None for cell in row):  # merged cells
            continue
        cells = [" ".join(clean_extracted_text(cell).split()) for cell in row]
        filled = [cell for cell in cells if cell]
        # Trailing blanks move nothing, so only a blank with a value after it is marked.
        if len(filled) < 2 or "" not in cells or not any(cells[cells.index("") + 1 :]):
            continue
        plain = " ".join(filled)
        if lines.count(plain) == 1:
            lines[lines.index(plain)] = " ".join(cell or "-" for cell in cells)
    return "\n".join(lines)


_RUN_ON_TOKEN_RE = re.compile(r"[A-Za-z]{3,}[A-Za-z0-9,.]*")
_NUMBER_WITH_THOUSANDS_RE = re.compile(r"\d{1,3}(?:,\d{3})+")


def _split_run_on(token: str, words: frozenset[str]) -> str:
    """Insert one space into a run-on token, at a case change or before a thousands-separated number.

    The text layer sometimes has no separator between adjacent words ("LongContext", "NIHRMachine",
    "contains24,970"). A split is accepted only when the token itself is not a document word, the left
    half is a document word of at least four letters, and the split is at a lowercase-to-uppercase
    boundary or before a number such as 24,970. Lowercase-only run-ons ("datasethttps") are not split:
    the same pattern also produced wrong splits inside ordinary words ("associated").
    """
    if token.lower() in words:
        return token
    cuts = []
    for cut in range(3, len(token)):
        left, right = token[:cut], token[cut:]
        if not left.isalpha() or len(left) < 4 or left.lower() not in words:
            continue
        camel_boundary = left[-1].islower() and right[0].isupper() and right.isalpha() and len(right) >= 4 and right.lower() in words
        if camel_boundary or _NUMBER_WITH_THOUSANDS_RE.fullmatch(right):
            cuts.append(cut)
    if len(cuts) != 1:
        return token
    cut = cuts[0]
    return token[:cut] + " " + token[cut:]


def _separate_run_on_words(text: str, words: frozenset[str]) -> str:
    if not words:
        return text
    return _RUN_ON_TOKEN_RE.sub(lambda m: _split_run_on(m.group(0), words), text)


def clean_extracted_text(text: str, words: frozenset[str] = frozenset()) -> str:
    """Normalize Unicode/ligatures, de-hyphenate line breaks, and clean whitespace."""
    if not text:
        return ""

    # NFKC decomposes ligatures (e.g., fi, fl, ff) and normalizes compatibility characters.
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")

    # Preserve hyphens in multi-hyphen compounds broken across lines (e.g., state-of-the-\nart).
    normalized = _COMPOUND_LINEBREAK_RE.sub(r"\1-\2", normalized)
    # Join ordinary words hyphenated across a single line break.
    normalized = _DEHYPHENATE_RE.sub(lambda m: _join_line_break(m, words), normalized)

    normalized = _separate_run_on_words(normalized, words)
    cleaned_lines: list[str] = []
    for line in normalized.split("\n"):
        collapsed = re.sub(r"[ \t]{2,}", " ", line.strip())
        cleaned_lines.append(collapsed)

    joined = "\n".join(cleaned_lines)
    joined = re.sub(r"\n{3,}", "\n\n", joined)
    return joined.strip()


def _find_gutter(narrow_blocks: list, page_width: float) -> float | None:
    """Return the x position of the gutter between the first two text columns, or None.

    Columns are recognised by their shared left edges: at least three narrow blocks starting at about
    the same x form a column start. A short centred title or author line starts somewhere else, so it
    does not create a column start. The gutter is the midpoint between the right edge of the left
    column's text and the left edge of the next column. If the two columns do not leave a real gap,
    or fewer than two column starts exist (single-column pages), no gutter is returned.
    """
    margin = 8.0
    # Paragraph indents (e.g. a first-line or abstract indent) put one column's starts a few points apart,
    # so starts within this wider tolerance belong to the same column.
    indent_tolerance = 20.0
    if len(narrow_blocks) < 6 or page_width <= 0:
        return None
    by_left = sorted(narrow_blocks, key=lambda b: float(b[0]))
    clusters: list[list] = []
    for b in by_left:
        if clusters and float(b[0]) - float(clusters[-1][-1][0]) <= indent_tolerance:
            clusters[-1].append(b)
        else:
            clusters.append([b])
    columns = [c for c in clusters if len(c) >= 3]
    if len(columns) < 2:
        return None
    left, right = columns[0], columns[1]
    left_edge = max(float(b[2]) for b in left)
    right_edge = min(float(b[0]) for b in right)
    # A real column gutter can be narrow (RAG survey p.1 has about 12pt), so only a gap that is
    # narrower than the band margin is rejected here.
    if right_edge - left_edge < margin:
        return None
    return (left_edge + right_edge) / 2


def _cluster_columns_by_xgap(blocks: list, page_width: float) -> tuple[list[list], list] | None:
    """Group blocks into left-to-right column bands separated by a wide shared gap.

    Wide blocks (title banners, watermarks, table-spanning captions) typically cover
    more than one eventual column's width and would otherwise merge separate columns
    into one band; they are set aside first using the width of narrow blocks as a
    column-width estimate, then classified against the resulting bands afterward.

    Returns (columns, spanning_blocks), or None if blocks don't separate into 2+ bands.
    """
    margin = 8.0
    widths = sorted(float(b[2]) - float(b[0]) for b in blocks)
    median_width = widths[len(widths) // 2] if widths else 0.0
    # A block much wider than the typical block is presumed to span multiple columns
    # and is excluded from band detection; anything up to ~1.4x the median still counts
    # as a normal single-column block (headings, short lines, etc. are often narrower,
    # which is why we compare against the page width / 2 as a floor, not just the median).
    narrow_cutoff = max(median_width * 1.6, page_width * 0.42)
    narrow_blocks = [b for b in blocks if (float(b[2]) - float(b[0])) <= narrow_cutoff]
    if len(narrow_blocks) < 4:
        return None

    # A short centred title or author line can be "narrow" yet still cross the gutter. Left in place it
    # bridges the two columns into one band, so the page falls back to plain sorting (interleaved text).
    # Such blocks are set aside for band detection; they are still placed as spanning blocks below.
    gutter = _find_gutter(narrow_blocks, page_width)
    if gutter is not None:
        # Only blocks that really straddle the gutter are set aside. A column's own line that ends just short
        # of the gutter (RAG survey, Lost in the Middle) must stay.
        narrow_blocks = [b for b in narrow_blocks if not (float(b[0]) < gutter - 8.0 and float(b[2]) > gutter + 8.0)]
        if len(narrow_blocks) < 4:
            return None

    intervals = sorted((float(b[0]), float(b[2])) for b in narrow_blocks)
    bands: list[list[float]] = []
    for x0, x1 in intervals:
        if bands and x0 <= bands[-1][1] + margin:
            bands[-1][1] = max(bands[-1][1], x1)
        else:
            bands.append([x0, x1])

    if len(bands) < 2:
        return None

    def band_of(b) -> int | None:
        x0, x1 = float(b[0]), float(b[2])
        matches = [i for i, (bx0, bx1) in enumerate(bands) if x0 >= bx0 - margin and x1 <= bx1 + margin]
        return matches[0] if len(matches) == 1 else None

    columns: list[list] = [[] for _ in bands]
    spanning: list = []
    for b in blocks:
        idx = band_of(b)
        if idx is None:
            spanning.append(b)
        else:
            columns[idx].append(b)

    non_empty_columns = [c for c in columns if len(c) >= 2]
    if len(non_empty_columns) < 2:
        return None
    return columns, spanning


_RTL_BIDI_CLASSES = frozenset({"AL", "R"})  # Arabic Letter, Right-to-Left (covers Urdu/Arabic/Hebrew)


_BARE_PAGE_NUMBER_RE = re.compile(r"(?i)(?:page\s+)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?")


def _is_predominantly_rtl(sample_text: str) -> bool:
    """True if the strong-direction characters in sample_text are mostly right-to-left.

    Used for D13-03: PyMuPDF's sort=True orders spans by ascending x-coordinate, which
    is the correct reading order for left-to-right scripts but exactly reverses the
    logical reading order for right-to-left scripts such as Urdu and Arabic.
    """
    rtl = ltr = 0
    for ch in sample_text:
        bidi = unicodedata.bidirectional(ch)
        if bidi in _RTL_BIDI_CLASSES:
            rtl += 1
        elif bidi == "L":
            ltr += 1
    return rtl > 0 and rtl >= ltr


def _is_side_margin_stamp(block, page_width: float) -> bool:
    """True for a narrow, tall block hugging the left or right page edge (a rotated margin stamp)."""
    x0, y0, x1, y1 = (float(v) for v in block[:4])
    width = x1 - x0
    height = y1 - y0
    at_edge = x1 <= page_width * 0.07 or x0 >= page_width * 0.93
    return at_edge and width <= page_width * 0.07 and height >= 3 * width


def _extract_page_text_in_reading_order(page: pymupdf.Page) -> str:
    """Extract page text in reading order for 2+ column layouts, falling back to sort=True.

    Blocks are grouped into left-to-right column bands by their horizontal extent
    (D9-02: handles any column count, not only exactly two). A block that straddles
    more than one band (e.g. a title or footnote) is treated as spanning text and
    placed above or below the columns it is adjacent to, when that placement is
    unambiguous; otherwise the whole page falls back to the simple sorted order.

    D13-03: sort=True assumes left-to-right, top-left-origin geometry. That assumption
    breaks for predominantly right-to-left text (Urdu/Arabic), where it reverses each
    line's logical order, and for pages rotated 180 degrees, where it both reverses
    line order and runs words together. PyMuPDF's own unsorted block/line extraction
    already accounts for the page's rotation matrix and preserves a script's natural
    glyph order, so both cases use the plain (unsorted) extraction instead.
    """
    plain_text = page.get_text() or ""
    if page.rotation == 180 or _is_predominantly_rtl(plain_text):
        return plain_text

    page_width = float(page.rect.width or 0.0)
    if page_width > 0:
        blocks = [
            b for b in page.get_text("blocks")
            if len(b) >= 7 and b[6] == 0 and str(b[4]).strip()
        ]
        # D9-02/D8-05: a page number in the margin is not part of the column above or below it.
        height = float(page.rect.height)
        numbers = [
            b for b in blocks
            if _BARE_PAGE_NUMBER_RE.fullmatch(str(b[4]).strip())
            and (float(b[3]) <= height * _MARGIN_BAND or float(b[1]) >= height * (1 - _MARGIN_BAND))
        ]
        blocks = [b for b in blocks if b not in numbers]
        # A rotated side stamp (e.g. an arXiv identifier down the left margin) is neither above nor below
        # the columns, so it blocked the column check and forced plain sorting (BERT p.1). It is set aside
        # and appended after the body text instead.
        stamps = [b for b in blocks if _is_side_margin_stamp(b, page_width)]
        blocks = [b for b in blocks if b not in stamps]
        if len(blocks) >= 4:
            clustered = _cluster_columns_by_xgap(blocks, page_width)
            if clustered is not None:
                columns, spanning_blocks = clustered
                columns = [c for c in columns if c]
                col_top = min(float(b[1]) for c in columns for b in c)
                col_bottom = max(float(b[3]) for c in columns for b in c)
                # Only apply column ordering when spanning blocks are strictly above/below columns.
                if all(float(b[3]) <= col_top + 4 or float(b[1]) >= col_bottom - 4 for b in spanning_blocks):
                    top_span = sorted(
                        [b for b in spanning_blocks if float(b[3]) <= col_top + 4],
                        key=lambda b: (float(b[1]), float(b[0])),
                    )
                    bottom_span = sorted(
                        [b for b in spanning_blocks if float(b[1]) >= col_bottom - 4],
                        key=lambda b: (float(b[1]), float(b[0])),
                    )
                    for b in numbers:
                        (top_span if float(b[3]) <= height * _MARGIN_BAND else bottom_span).append(b)
                    top_span.sort(key=lambda b: (float(b[1]), float(b[0])))
                    bottom_span.sort(key=lambda b: (float(b[1]), float(b[0])))
                    # Columns are read left to right, each top to bottom.
                    columns_sorted = sorted(columns, key=lambda c: min(float(b[0]) for b in c))
                    ordered = list(top_span)
                    for col in columns_sorted:
                        ordered.extend(sorted(col, key=lambda b: (float(b[1]), float(b[0]))))
                    ordered.extend(bottom_span)
                    ordered.extend(sorted(stamps, key=lambda b: (float(b[0]), float(b[1]))))
                    return "\n\n".join(str(b[4]).strip() for b in ordered)

    return page.get_text("text", sort=True) or plain_text


def _is_strippable_margin_line(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) < 6 or len(stripped) > 120:
        return False
    if stripped.lower() in _PROTECTED_HEADINGS:
        return False
    return True


_MARGIN_BAND = 0.12  # outer fraction of the page height where running headers/footers live
_MARGIN_GAP = 0.8  # minimum blank space to the nearest other line, in line heights


def _squash(text: str) -> str:
    return "".join(clean_extracted_text(text).split())


def _margin_line_keys(page: pymupdf.Page) -> tuple[set[str], set[str]]:
    """Return (header, footer) line keys: text in the outer band AND set apart from the body (D13-01)."""
    rows: list[list] = []  # [y0, y1, [(x0, text), ...]]
    lines = []
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            text = "".join(span.get("text", "") for span in line.get("spans", []))
            if text.strip():
                rect = pymupdf.Rect(line["bbox"]) * page.rotation_matrix
                lines.append((rect.y0, rect.y1, rect.x0, text))
    for y0, y1, x0, text in sorted(lines):
        if rows and (y0 + y1) / 2 < rows[-1][1]:
            rows[-1][1] = max(rows[-1][1], y1)
            rows[-1][2].append((x0, text))
        else:
            rows.append([y0, y1, [(x0, text)]])

    height = float(page.rect.height)

    def cluster(ordered: list[list]) -> list[list]:
        """Rows stacked tightly from the page edge inwards (e.g. page number plus banner)."""
        group = ordered[:1]
        for row in ordered[1:]:
            edge = group[-1]
            space = max(row[0] - edge[1], edge[0] - row[1])
            if space >= _MARGIN_GAP * (edge[1] - edge[0]):
                break
            group.append(row)
        return group

    def keys(group: list[list]) -> set[str]:
        found: set[str] = set()
        for _, _, parts in group:
            found |= {_squash(t) for _, t in parts}
            found.add(_squash(" ".join(t for _, t in sorted(parts))))
        return found

    top, bottom = cluster(rows), cluster(rows[::-1])
    header = keys(top) if top and max(r[1] for r in top) <= height * _MARGIN_BAND else set()
    footer = keys(bottom) if bottom and min(r[0] for r in bottom) >= height * (1 - _MARGIN_BAND) else set()
    return header, footer


def _strip_repeated_headers_footers(
    page_texts: list[str], margins: list[tuple[set[str], set[str]]]
) -> tuple[list[str], list[str]]:
    """Strip lines repeated in the isolated page margins. Returns (texts, removed lines).

    A line is removed only where it sits in the margin; identical text inside the body is kept."""
    num_pages = len(page_texts)
    if num_pages < 3:
        return page_texts, []

    min_occurrences = max(3, math.ceil(num_pages * 0.6))
    split_pages = [text.split("\n") if text else [] for text in page_texts]

    candidates: list[tuple[str | None, str | None]] = []
    for lines, (header, footer) in zip(split_pages, margins):
        non_empty = [ln.strip() for ln in lines if ln.strip()]
        first = non_empty[0] if non_empty else None
        last = non_empty[-1] if len(non_empty) > 1 else None
        candidates.append((
            first if first and _is_strippable_margin_line(first) and _squash(first) in header else None,
            last if last and _is_strippable_margin_line(last) and _squash(last) in footer else None,
        ))

    headers = {ln for ln, n in Counter(h for h, _ in candidates if h).items() if n >= min_occurrences}
    footers = {ln for ln, n in Counter(f for _, f in candidates if f).items() if n >= min_occurrences}
    if not headers and not footers:
        return page_texts, []

    cleaned_pages: list[str] = []
    for lines, (first, last) in zip(split_pages, candidates):
        working = list(lines)
        while working and not working[0].strip():
            working.pop(0)
        while working and not working[-1].strip():
            working.pop()
        if working and first in headers and working[0].strip() == first:
            working.pop(0)
        if working and last in footers and working[-1].strip() == last:
            working.pop()
        cleaned_pages.append(re.sub(r"\n{3,}", "\n\n", "\n".join(working)).strip())

    return cleaned_pages, sorted(headers | footers)


_PAGE_FOOTER_RE = re.compile(r"(?i)page\s+\d+(?:\s*(?:of|/)\s*\d+)?")


def _strip_page_number_lines(text: str, margins: tuple[set[str], set[str]]) -> str:
    """Drop a "Page N" line set apart in a margin. The number changes per page, so it never repeats (D9-12)."""
    lines = text.strip().split("\n")
    for index, keys in ((0, margins[0]), (-1, margins[1])):
        if len(lines) > 1 and _PAGE_FOOTER_RE.fullmatch(lines[index].strip()) and _squash(lines[index].strip()) in keys:
            lines.pop(index)
    return "\n".join(lines).strip()


def _has_large_image(page: pymupdf.Page) -> bool:
    """An image over a fifth of the page; any text inside it is not read (D13-11)."""
    area = abs(page.rect.width * page.rect.height)
    return any(abs((pymupdf.Rect(i["bbox"]) & page.rect).get_area()) > area * 0.2 for i in page.get_image_info())


def _clean_metadata_value(value: str | None) -> str | None:
    if not value:
        return None
    stripped = " ".join(unicodedata.normalize("NFKC", value).split()).strip()
    return stripped[:500] or None  # D13-07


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


def _infer_title_from_first_page(
    page: pymupdf.Page, *, min_ratio: float = 1.35, min_abs: float = 13.0, skip_banners: bool = False
) -> str | None:
    """Infer a plausible title from Page 1 upper-half dominant font spans, or None.

    ``min_ratio``/``min_abs``/``skip_banners`` allow a relaxed second pass (F4)."""
    page_height = float(page.rect.height or 0.0)
    upper_limit = page_height * 0.55 if page_height > 0 else float("inf")

    page_dict = page.get_text("dict")
    all_sizes: list[float] = []
    candidates: list[tuple[str, float, float]] = []

    for block in page_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            bbox = line.get("bbox", (0.0, 0.0, 0.0, 0.0))
            y0 = float(bbox[1])
            parts: list[str] = []
            max_size = 0.0
            prev_x1: float | None = None
            for span in line.get("spans", []):
                text = span.get("text", "")
                size = float(span.get("size", 0.0))
                if size > 0:
                    all_sizes.append(size)
                if text.strip():
                    span_bbox = span.get("bbox", (0.0, 0.0, 0.0, 0.0))
                    gap = float(span_bbox[0]) - prev_x1 if prev_x1 is not None else 0.0
                    # Word spaces are often only positions between spans, so a clear horizontal gap is a space.
                    if prev_x1 is not None and gap > max(size, 1.0) * 0.12:
                        parts.append(" ")
                    parts.append(text)
                    prev_x1 = float(span_bbox[2])
                    max_size = max(max_size, size)

            line_text = " ".join(unicodedata.normalize("NFKC", "".join(parts)).split()).strip()
            if not line_text or y0 > upper_limit:
                continue
            if skip_banners and page_metadata.looks_like_banner(line_text):
                continue
            if (
                _URL_OR_EMAIL_RE.search(line_text)
                or _PURE_NUMERIC_OR_PUNCT_RE.match(line_text)
                or _ARXIV_STAMP_RE.match(line_text)
                or _CAPTION_RE.match(line_text)
            ):
                continue
            candidates.append((line_text, max_size, y0))

    if not candidates or not all_sizes:
        return None

    body_size = median(all_sizes)
    min_title_size = max(min_abs, body_size * min_ratio)
    large_candidates = [c for c in candidates if c[1] >= min_title_size]
    if not large_candidates:
        return None

    top_size = max(c[1] for c in large_candidates)
    top_lines = [c for c in large_candidates if abs(c[1] - top_size) <= 0.5]
    top_lines.sort(key=lambda c: c[2])

    # Group vertically adjacent lines; reject if multiple disconnected large-font groups exist.
    groups: list[list[str]] = [[top_lines[0][0]]]
    prev_y = top_lines[0][2]
    max_line_gap = top_size * 2.2
    for text, _, y0 in top_lines[1:]:
        if y0 - prev_y <= max_line_gap:
            groups[-1].append(text)
        else:
            groups.append([text])
        prev_y = y0

    if len(groups) > 1:
        return None

    candidate_title = " ".join(groups[0]).strip()
    words = candidate_title.split()
    if len(words) < 2 or len(words) > 25 or len(candidate_title) > 200:
        return None
    if candidate_title.lower() in _PROTECTED_HEADINGS:
        return None
    return candidate_title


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


def _page_ranges(numbers: list[int]) -> str:
    ranges: list[str] = []
    start = prev = numbers[0]
    for n in numbers[1:] + [None]:  # type: ignore[list-item]
        if n is not None and n == prev + 1:
            prev = n
            continue
        ranges.append(str(start) if start == prev else f"{start}-{prev}")
        if n is not None:
            start = prev = n
    return ", ".join(ranges)


# D13-02: a font without a usable character map extracts as control, private-use or U+FFFD
# characters. Stray ones occur in good papers (0.05% measured), so require both limits.
_UNREADABLE_MIN_COUNT = 4
_UNREADABLE_MIN_RATIO = 0.02


def _looks_unreadable(text: str) -> bool:
    bad = sum(
        1 for ch in text
        if ch == "\ufffd" or (ch not in "\t\n\r" and unicodedata.category(ch) in ("Cc", "Co"))
    )
    return bad >= _UNREADABLE_MIN_COUNT and bad >= len(text) * _UNREADABLE_MIN_RATIO


def _has_hidden_text(page: pymupdf.Page) -> bool:
    """Invisible (render mode 3 or zero opacity) or pure white text. It is kept, and reported (D10-05)."""
    return any(
        (span["type"] == 3 or span["opacity"] == 0 or all(c >= 0.99 for c in span["color"]))
        and any(chr(ch[0]).strip() for ch in span["chars"])
        for span in page.get_texttrace()
    )


_SUPERSCRIPT_RE = re.compile(r"[-\u2212+]?\d{1,3}|[dikntxNT]")  # also common letter exponents


def _mark_superscripts(page: pymupdf.Page, text: str) -> str:
    """Write a raised exponent as base^exp, so 10^-4 is not read as "10-4" (D13-06).

    Only numbers and one- or two-letter symbols are treated as a base. A flat token is rewritten
    only when every occurrence of it on the page is raised.
    """
    raised: Counter[tuple[str, str]] = Counter()
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            for prev, span in zip(spans, spans[1:]):
                exp = span["text"].strip()
                if not span["flags"] & 1 or not _SUPERSCRIPT_RE.fullmatch(exp):
                    continue
                if base := re.search(r"(?<![^\W_])(\d+|[^\W\d_]{1,2})$", prev["text"]):
                    raised[base.group(1), exp] += 1
    for (base, exp), count in raised.items():
        flat = re.compile(rf"(?<![A-Za-z0-9.]){re.escape(base + exp)}(?![A-Za-z0-9])")
        if len(flat.findall(text)) == count:
            text = flat.sub(lambda _: f"{base}^{exp}", text)
    return text


def _check_form_expansion(doc: pymupdf.Document) -> None:
    """Refuse pages whose nested forms draw text an extreme number of times (D13-04).

    Runs before any text extraction. Forms without text (chart markers) are not counted.
    """
    limit = int(os.getenv("MAX_FORM_TEXT_DRAWS", "20000"))
    own_text: dict[int, bool] = {}
    total = 0
    for page in doc:
        children: dict[int, dict[str, int]] = {}
        for xref, name, invoker, _ in page.get_xobjects():
            children.setdefault(invoker, {})[name] = xref
        if not children:
            continue
        memo: dict[int, int] = {}

        def draws(xref: int) -> int:
            if xref in memo:
                return memo[xref]
            memo[xref] = 0  # breaks cycles
            stream = (doc.xref_stream(xref) if xref else page.read_contents()) or b""
            if xref and xref not in own_text:
                own_text[xref] = re.search(rb"\bBT\b", stream) is not None
            names = children.get(xref, {})
            count = int(xref != 0 and own_text[xref])
            if names:
                for used in re.findall(rb"/([^\s/<>\[\]()]+)\s+Do\b", stream):
                    plain = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m[1], 16)]), used)  # PDF name escapes
                    child = names.get(plain.decode("latin-1"))
                    if child:
                        count = min(count + draws(child), limit + 1)
            memo[xref] = count
            return count

        total += draws(0)
        if total > limit * 10 or draws(0) > limit:
            raise InvalidPDFError(
                f"PDF page {page.number + 1} repeats nested content too many times to be read safely."
            )


def _quality_warnings(page_texts: list[str], is_repaired: bool) -> list[str]:
    """Ingestion-quality warnings (F1). A repair flag alone is not a warning if every page has text."""
    empty = [i + 1 for i, t in enumerate(page_texts) if not t.strip()]
    total = len(page_texts)
    garbled = [i + 1 for i, t in enumerate(page_texts) if _looks_unreadable(t)]
    garbled_warnings = []
    if garbled:
        garbled_warnings.append(
            f"{len(garbled)} of {total} pages appear to contain unreadable text (pages "
            f"{_page_ranges(garbled)}), probably from a font without a usable character map; "
            "search, answers and summaries may be wrong for them."
        )
    if not empty:
        return garbled_warnings
    msg = (
        f"{len(empty)} of {total} pages have no extractable text (pages {_page_ranges(empty)}); "
        "their content is missing from search, answers and summaries."
    )
    warnings = [msg]
    if is_repaired:
        trailing = empty[-1] == total
        warnings.append(
            "The PDF structure was damaged and automatically repaired"
            + ("; the file is probably truncated." if trailing else "; some content may be missing.")
        )
    return warnings + garbled_warnings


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

        max_pages = int(os.getenv("MAX_PDF_PAGES", "2000"))  # D10-12
        if doc.page_count > max_pages:
            raise InvalidPDFError(f"PDF has {doc.page_count} pages; the limit is {max_pages}.")

        _check_form_expansion(doc)

        metadata = doc.metadata or {}
        embedded_title = _clean_metadata_value(metadata.get("title"))
        title = None if _is_generic_title(embedded_title, file_path) else embedded_title
        title_source: str | None = "pdf_metadata" if title else None
        first_page = doc.load_page(0)
        if title is None:
            title = _infer_title_from_first_page(first_page)
            title_source = "first_page:font" if title else None
        if title is None:
            title = _infer_title_from_first_page(first_page, min_ratio=1.12, min_abs=11.0, skip_banners=True)
            title_source = "first_page:font_relaxed" if title else None
        if title is None:
            title = page_metadata.title_above_byline(first_page.get_text())
            title_source = "first_page:above_byline" if title else None

        raw_first = first_page.get_text()
        raw_second = doc.load_page(1).get_text() if doc.page_count > 1 else ""

        authors = _clean_metadata_value(metadata.get("author"))
        authors_source: str | None = "pdf_metadata" if authors else None
        if authors is None:
            authors = page_metadata.extract_authors(raw_first, title)
            authors_source = "first_page:byline" if authors else None

        year = _parse_publication_year(metadata)
        year_source: str | None = "pdf_metadata" if year is not None else None
        if year is None:
            year, year_source = page_metadata.extract_year(raw_first, raw_second)

        raw_cleaned_texts: list[str] = []
        page_headings: list[list[str]] = []
        margins: list[tuple[set[str], set[str]]] = []
        hidden_pages: list[int] = []
        image_pages: list[int] = []
        words = _document_words([page.get_text() for page in doc])
        for idx in range(doc.page_count):
            page = doc.load_page(idx)
            if _has_hidden_text(page):
                hidden_pages.append(idx + 1)
            if _has_large_image(page):
                image_pages.append(idx + 1)
            raw_text = _extract_page_text_in_reading_order(page)
            cleaned = _mark_superscripts(page, clean_extracted_text(raw_text, words))
            raw_cleaned_texts.append(_mark_empty_cells(page, cleaned))
            margins.append(_margin_line_keys(page))
            page_headings.append(_detect_section_headings(page, doc_title=title))

        final_texts, removed_lines = _strip_repeated_headers_footers(raw_cleaned_texts, margins)
        final_texts = [_strip_page_number_lines(t, m) for t, m in zip(final_texts, margins)]

        if all(not text.strip() for text in final_texts):
            raise EmptyPDFTextError(
                "PDF contains no extractable text; scanned or image-only PDFs without OCR are not supported."
            )

        warnings = _quality_warnings(final_texts, bool(getattr(doc, "is_repaired", False)))
        if hidden_pages:
            warnings.append(
                f"Pages {_page_ranges(hidden_pages)} contain invisible or white text. It may be hidden from readers "
                "but is used in search and answers."
            )
        # Pages with no text at all are already reported by _quality_warnings.
        if image_pages := [n for n in image_pages if final_texts[n - 1].strip()]:
            warnings.append(
                f"Pages {_page_ranges(image_pages)} contain large images. Any text inside images is not read."
            )
        if removed_lines:
            shown = "; ".join(f"'{line}'" for line in removed_lines)
            warnings.append(f"Removed repeated page header/footer text: {shown}.")
        pages_with_text = sum(1 for t in final_texts if t.strip())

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
            warnings=warnings,
            pages_with_text=pages_with_text,
            title_source=title_source,
            authors_source=authors_source,
            year_source=year_source,
        )
    except (InvalidPDFError, EncryptedPDFError, EmptyPDFTextError):
        raise
    except (pymupdf.FileDataError, RuntimeError) as exc:
        raise CorruptedPDFError("PDF content is corrupted or unreadable.") from exc
    except Exception as exc:
        raise ExtractionError("Unexpected error during PDF extraction.") from exc
    finally:
        doc.close()
