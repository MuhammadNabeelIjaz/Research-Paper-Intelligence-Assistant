"""Section-aware recursive text chunking with character-to-page span tracking."""

from __future__ import annotations

import re
from collections.abc import Sequence

from research_assistant.chunking.exceptions import InvalidChunkConfigError
from research_assistant.chunking.models import DocumentChunk
from research_assistant.documents.models import DocumentPage

_SEPARATORS: tuple[str, ...] = ("\n\n", "\n", ". ", " ")

DEFAULT_MIN_CHUNK_CHARS = 100
_REFERENCES_SECTION_RE = re.compile(
    r"^\W*(?:\d+\.?\s*|[IVX]+\.?\s*)?(?:references|bibliography|works cited|literature cited)\W*$",
    re.IGNORECASE,
)


def is_references_section(section: str | None) -> bool:
    """True when a section label denotes the reference list (kept in the DB, never indexed)."""
    return bool(section and _REFERENCES_SECTION_RE.match(section.strip()))


def _merge_small_chunks(chunks: list[DocumentChunk], min_chars: int) -> list[DocumentChunk]:
    """Merge chunks shorter than ``min_chars`` (typically bare headings) into a neighbour (F2/F7 noise)."""
    if min_chars <= 0 or len(chunks) < 2:
        return chunks
    work = list(chunks)
    out: list[DocumentChunk] = []
    i = 0
    while i < len(work):
        cur = work[i]
        if len(cur.text) >= min_chars:
            out.append(cur)
            i += 1
            continue
        if i + 1 < len(work):  # prepend the short chunk to the next one (heading + its content)
            nxt = work[i + 1]
            work[i + 1] = DocumentChunk(
                document_id=nxt.document_id,
                chunk_index=nxt.chunk_index,
                text=f"{cur.text}\n\n{nxt.text}",
                char_count=len(cur.text) + 2 + len(nxt.text),
                page_start=min(cur.page_start, nxt.page_start),
                page_end=max(cur.page_end, nxt.page_end),
                section=nxt.section,
                kind=nxt.kind,
            )
        elif out:  # trailing short chunk: append to the previous one
            prev = out.pop()
            out.append(
                DocumentChunk(
                    document_id=prev.document_id,
                    chunk_index=prev.chunk_index,
                    text=f"{prev.text}\n\n{cur.text}",
                    char_count=len(prev.text) + 2 + len(cur.text),
                    page_start=min(prev.page_start, cur.page_start),
                    page_end=max(prev.page_end, cur.page_end),
                    section=prev.section,
                    kind=prev.kind,
                )
            )
        else:
            out.append(cur)
        i += 1
    return [
        DocumentChunk(
            document_id=c.document_id,
            chunk_index=idx,
            text=c.text,
            char_count=c.char_count,
            page_start=c.page_start,
            page_end=c.page_end,
            section=c.section,
            kind=c.kind,
        )
        for idx, c in enumerate(out)
    ]


def validate_chunk_config(chunk_size: int, chunk_overlap: int) -> None:
    """Validate chunk_size and chunk_overlap parameters."""
    if chunk_size <= 0:
        raise InvalidChunkConfigError(f"chunk_size must be greater than 0, got {chunk_size}.")
    if chunk_overlap < 0:
        raise InvalidChunkConfigError(f"chunk_overlap must be >= 0, got {chunk_overlap}.")
    if chunk_overlap >= chunk_size:
        raise InvalidChunkConfigError(
            f"chunk_overlap ({chunk_overlap}) must be less than chunk_size ({chunk_size})."
        )


def _split_page_by_headings(
    page: DocumentPage,
    inherited_section: str | None,
) -> tuple[list[tuple[str | None, str, int]], str | None]:
    """Split a single page into ordered (section, text, page_number) segments."""
    text = page.text
    if not text or not text.strip():
        next_section = (
            page.section_headings[-1]
            if page.section_headings
            else (page.active_section if page.active_section is not None else inherited_section)
        )
        return [], next_section

    if not page.section_headings:
        sec = page.active_section if page.active_section is not None else inherited_section
        return [(sec, text.strip(), page.page_number)], sec

    matched: list[tuple[int, str]] = []
    cursor = 0
    for heading in page.section_headings:
        line_pattern = re.compile(rf"(?m)^[ \t]*{re.escape(heading)}[ \t]*$")
        line_match = line_pattern.search(text, pos=cursor)
        if line_match is not None:
            matched.append((line_match.start(), heading))
            cursor = line_match.end()
            continue

        # Conservative substring fallback if heading is inline with whitespace differences.
        idx = text.find(heading, cursor)
        if idx != -1:
            matched.append((idx, heading))
            cursor = idx + len(heading)

    if not matched:
        sec = page.active_section if page.active_section is not None else inherited_section
        return [(sec, text.strip(), page.page_number)], page.section_headings[-1]

    segments: list[tuple[str | None, str, int]] = []
    first_pos = matched[0][0]
    if first_pos > 0:
        prefix = text[:first_pos].strip()
        if prefix:
            segments.append((inherited_section, prefix, page.page_number))

    for idx, (pos, heading) in enumerate(matched):
        end_pos = matched[idx + 1][0] if idx + 1 < len(matched) else len(text)
        seg_text = text[pos:end_pos].strip()
        if seg_text:
            segments.append((heading, seg_text, page.page_number))

    return segments, page.section_headings[-1]


def _group_segments_by_section(
    segments: list[tuple[str | None, str, int]],
) -> list[tuple[str | None, str, list[tuple[int, int, int]]]]:
    """Group consecutive segments with the same section into continuous streams with page spans."""
    if not segments:
        return []

    grouped: list[tuple[str | None, str, list[tuple[int, int, int]]]] = []
    current_section = segments[0][0]
    parts: list[str] = []
    spans: list[tuple[int, int, int]] = []
    offset = 0

    for section, seg_text, page_num in segments:
        if section != current_section:
            grouped.append((current_section, "".join(parts), spans))
            current_section = section
            parts = []
            spans = []
            offset = 0

        if parts:
            parts.append("\n\n")
            offset += 2

        start = offset
        parts.append(seg_text)
        offset += len(seg_text)
        spans.append((start, offset, page_num))

    if parts:
        grouped.append((current_section, "".join(parts), spans))

    return grouped


def _trim_span(text: str, start: int, end: int) -> tuple[int, int] | None:
    """Trim leading and trailing whitespace from text[start:end] and return adjusted offsets."""
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return (start, end) if start < end else None


def _decompose_span(
    text: str,
    start: int,
    end: int,
    chunk_size: int,
    chunk_overlap: int,
    sep_index: int = 0,
) -> list[tuple[int, int]]:
    """Recursively decompose text[start:end] into spans each <= chunk_size."""
    trimmed = _trim_span(text, start, end)
    if trimmed is None:
        return []
    start, end = trimmed

    if end - start <= chunk_size:
        return [(start, end)]

    if sep_index >= len(_SEPARATORS):
        # Character-level fallback with overlap for unbreakable tokens.
        step = chunk_size - chunk_overlap
        spans: list[tuple[int, int]] = []
        pos = start
        while pos < end:
            slice_end = min(pos + chunk_size, end)
            spans.append((pos, slice_end))
            if slice_end >= end:
                break
            pos += step
        return spans

    sep = _SEPARATORS[sep_index]
    sub_spans: list[tuple[int, int]] = []
    cursor = start
    while cursor < end:
        found = text.find(sep, cursor, end)
        if found == -1:
            piece_end = end
            next_cursor = end
        elif sep == ". ":
            # Keep the period attached to the preceding sentence.
            piece_end = found + 1
            next_cursor = found + len(sep)
        else:
            piece_end = found
            next_cursor = found + len(sep)

        sub_spans.extend(
            _decompose_span(text, cursor, piece_end, chunk_size, chunk_overlap, sep_index + 1)
        )
        cursor = next_cursor

    return sub_spans


def _snap_overlap_start(text: str, min_start: int, ideal_start: int, limit_end: int) -> int:
    """Snap overlap start forward to a clean word boundary when feasible."""
    pos = max(min_start, ideal_start)
    if pos == 0 or pos >= limit_end:
        return pos
    if not text[pos - 1].isspace() and not text[pos].isspace():
        cursor = pos
        while cursor < limit_end and not text[cursor].isspace():
            cursor += 1
        while cursor < limit_end and text[cursor].isspace():
            cursor += 1
        if cursor < limit_end:
            return cursor
    return pos


def _merge_spans_with_overlap(
    text: str,
    pieces: list[tuple[int, int]],
    chunk_size: int,
    chunk_overlap: int,
) -> list[tuple[int, int]]:
    """Merge atomic spans into <= chunk_size chunks with overlap, guaranteeing forward progress."""
    if not pieces:
        return []

    chunks: list[tuple[int, int]] = []
    idx = 0
    prev_start = 0
    prev_end = 0

    while idx < len(pieces):
        p_start, p_end = pieces[idx]
        chunk_start = p_start

        # Apply overlap only for non-character-fallback pieces that do not already overlap.
        if chunks and chunk_overlap > 0 and p_start >= prev_end:
            min_fit_start = p_end - chunk_size
            ideal_overlap_start = max(prev_start + 1, prev_end - chunk_overlap, min_fit_start)
            candidate_start = _snap_overlap_start(
                text, max(prev_start + 1, min_fit_start), ideal_overlap_start, p_start
            )
            if candidate_start < p_start and (p_end - candidate_start) <= chunk_size:
                chunk_start = candidate_start

        chunk_end = p_end
        next_idx = idx + 1
        while next_idx < len(pieces):
            cand_end = pieces[next_idx][1]
            if cand_end - chunk_start <= chunk_size:
                chunk_end = cand_end
                next_idx += 1
            else:
                break

        trimmed = _trim_span(text, chunk_start, chunk_end)
        if trimmed is not None:
            t_start, t_end = trimmed
            chunks.append((t_start, t_end))
            prev_start = t_start
            prev_end = t_end

        idx = next_idx

    return chunks


def _resolve_page_range(
    chunk_start: int,
    chunk_end: int,
    page_spans: list[tuple[int, int, int]],
) -> tuple[int, int]:
    """Return (page_start, page_end) for all page spans overlapping [chunk_start, chunk_end)."""
    overlapping = [
        page_num
        for span_start, span_end, page_num in page_spans
        if span_start < chunk_end and span_end > chunk_start
    ]
    if not overlapping:
        return page_spans[0][2], page_spans[0][2]
    return min(overlapping), max(overlapping)


def chunk_pages(
    document_id: str,
    pages: Sequence[DocumentPage],
    *,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
    min_chunk_chars: int = DEFAULT_MIN_CHUNK_CHARS,
) -> list[DocumentChunk]:
    """Split ordered DocumentPage records into section-isolated, overlapping DocumentChunks."""
    validate_chunk_config(chunk_size, chunk_overlap)
    if not pages:
        return []

    ordered_pages = sorted(pages, key=lambda p: p.page_number)
    inherited_section: str | None = None
    all_segments: list[tuple[str | None, str, int]] = []

    for page in ordered_pages:
        page_segments, inherited_section = _split_page_by_headings(page, inherited_section)
        all_segments.extend(page_segments)

    section_streams = _group_segments_by_section(all_segments)
    chunks: list[DocumentChunk] = []
    chunk_index = 0

    for section_name, section_text, page_spans in section_streams:
        pieces = _decompose_span(section_text, 0, len(section_text), chunk_size, chunk_overlap)
        merged = _merge_spans_with_overlap(section_text, pieces, chunk_size, chunk_overlap)

        for c_start, c_end in merged:
            chunk_text = section_text[c_start:c_end]
            if not chunk_text:
                continue
            page_start, page_end = _resolve_page_range(c_start, c_end, page_spans)
            chunks.append(
                DocumentChunk(
                    document_id=document_id,
                    chunk_index=chunk_index,
                    text=chunk_text,
                    char_count=len(chunk_text),
                    page_start=page_start,
                    page_end=page_end,
                    section=section_name,
                    kind="references" if is_references_section(section_name) else "body",
                )
            )
            chunk_index += 1

    return _merge_small_chunks(chunks, min_chunk_chars)
