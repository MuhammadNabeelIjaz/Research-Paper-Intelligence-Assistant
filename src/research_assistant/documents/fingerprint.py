"""Content fingerprints for duplicate detection (Stage 6, F6).

* ``content_fingerprint``: SHA-256 of the normalized page text (lower-cased, alphanumerics only).
  Equal fingerprints mean identical textual content even if the PDF bytes differ -> blocked.
* ``shingle_sketch``: bottom-k MinHash-style sketch of word 5-grams, used to estimate Jaccard
  similarity and containment against other documents -> near-duplicates are *flagged*, not blocked.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable

SHINGLE_WORDS = 5
SKETCH_SIZE = 512
NEAR_DUP_JACCARD = 0.80
NEAR_DUP_CONTAINMENT = 0.90
MIN_SHINGLES = 60  # tiny documents are never flagged as near-duplicates

_WORD_RE = re.compile(r"[a-z0-9]+")


def _words(texts: Iterable[str]) -> list[str]:
    return _WORD_RE.findall(" ".join(texts).lower())


def content_fingerprint(page_texts: Iterable[str]) -> str:
    return hashlib.sha256("".join(_words(page_texts)).encode("utf-8")).hexdigest()


def _hash64(s: str) -> int:
    return int.from_bytes(hashlib.blake2b(s.encode("utf-8"), digest_size=8).digest(), "big")


def build_sketch(page_texts: Iterable[str]) -> tuple[list[int], int]:
    """Return (sorted bottom-k hashes, total distinct shingle count)."""
    words = _words(page_texts)
    shingles = {" ".join(words[i : i + SHINGLE_WORDS]) for i in range(max(0, len(words) - SHINGLE_WORDS + 1))}
    hashes = sorted({_hash64(s) for s in shingles})
    return hashes[:SKETCH_SIZE], len(hashes)


def dump_sketch(sketch: list[int], total: int) -> str:
    return json.dumps({"n": total, "h": sketch})


def load_sketch(raw: str | None) -> tuple[list[int], int] | None:
    if not raw:
        return None
    try:
        data = json.loads(raw)
        return [int(x) for x in data["h"]], int(data["n"])
    except (ValueError, KeyError, TypeError):
        return None


def similarity(a: tuple[list[int], int], b: tuple[list[int], int]) -> tuple[float, float]:
    """Estimate (jaccard, max_containment) between two sketched documents."""
    (ha, na), (hb, nb) = a, b
    if not ha or not hb:
        return 0.0, 0.0
    sa, sb = set(ha), set(hb)
    if na <= SKETCH_SIZE and nb <= SKETCH_SIZE:  # sketches are complete -> exact values
        inter = len(sa & sb)
        return inter / len(sa | sb), max(inter / len(sa), inter / len(sb))
    limit = min(ha[-1] if na > SKETCH_SIZE else 2**64, hb[-1] if nb > SKETCH_SIZE else 2**64)
    ra = {h for h in sa if h <= limit}
    rb = {h for h in sb if h <= limit}
    if not ra or not rb:
        return 0.0, 0.0
    inter = len(ra & rb)
    return inter / len(ra | rb), max(inter / len(ra), inter / len(rb))


def is_near_duplicate(a: tuple[list[int], int], b: tuple[list[int], int]) -> tuple[bool, float]:
    """Return (flag, similarity score reported to the user)."""
    if a[1] < MIN_SHINGLES or b[1] < MIN_SHINGLES:
        return False, 0.0
    jac, cont = similarity(a, b)
    return (jac >= NEAR_DUP_JACCARD or cont >= NEAR_DUP_CONTAINMENT), round(max(jac, cont), 3)
