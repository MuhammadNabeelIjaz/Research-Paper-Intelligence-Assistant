"""Make untrusted text (PDF content, metadata, filenames, model output) inert in Streamlit markdown."""

from __future__ import annotations

import re
import string

_PUNCTUATION = re.compile(f"([{re.escape(string.punctuation)}])")
# Bare URLs and e-mail addresses are linked even when escaped, so break them with a zero-width space.
_AUTOLINK = re.compile(r"(?i)(?<=www)(?=\.)|(?<=http)(?=:)|(?<=https)(?=:)|(?=@)")


def md_safe(value: object) -> str:
    """Return ``value`` as literal single-line markdown text."""
    text = " ".join(str(value).split())
    return _PUNCTUATION.sub(r"\\\1", _AUTOLINK.sub("\u200b", text))
