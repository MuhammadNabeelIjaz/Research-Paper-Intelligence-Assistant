"""Shared pytest fixtures and synthetic PDF helpers."""

from __future__ import annotations

import os
from pathlib import Path

import pymupdf
import pytest
from starlette.testclient import TestClient

# TestClient sends "Host: testserver"; the API allows only loopback names unless told otherwise (D10-09).
os.environ["API_ALLOWED_HOSTS"] = "testserver"
# Keep a developer's .env secrets out of the tests (load_dotenv never overrides set variables).
os.environ["API_TOKEN"] = ""
os.environ["UI_PASSWORD"] = ""

# TestClient reports the client as "testclient"; act like a client on this computer.
_client_init = TestClient.__init__


def _loopback_client_init(self, *args, **kwargs) -> None:
    kwargs.setdefault("client", ("127.0.0.1", 50000))
    _client_init(self, *args, **kwargs)


TestClient.__init__ = _loopback_client_init


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove application environment variables before a test."""
    for key in (
        "APP_NAME",
        "APP_ENV",
        "LOG_LEVEL",
        "DATA_DIR",
        "DB_PATH",
        "PDF_STORAGE_DIR",
        "MAX_PDF_SIZE_MB",
        "CHUNK_SIZE",
        "CHUNK_OVERLAP",
        "EMBEDDING_PROVIDER",
        "EMBEDDING_MODEL",
        "CHROMA_PERSIST_DIR",
        "LLM_PROVIDER",
        "LLM_MODEL",
        "LLM_API_KEY",
        "LLM_BASE_URL",
        "API_HOST",
        "API_PORT",
    ):
        monkeypatch.delenv(key, raising=False)


def build_pdf_bytes(
    pages: list[str] | None = None,
    *,
    title: str | None = None,
    author: str | None = None,
    creation_date: str | None = None,
    encrypt_password: str | None = None,
    heading: str | None = None,
) -> bytes:
    """Generate an in-memory PDF for testing using PyMuPDF."""
    doc = pymupdf.open()
    page_texts = pages or ["Sample research paper content on page 1."]

    for idx, text in enumerate(page_texts):
        page = doc.new_page()
        y = 72
        if idx == 0 and heading:
            page.insert_text((72, y), heading, fontsize=18)
            y += 32
        page.insert_text((72, y), text, fontsize=11)

    metadata: dict[str, str] = {}
    if title is not None:
        metadata["title"] = title
    if author is not None:
        metadata["author"] = author
    if creation_date is not None:
        metadata["creationDate"] = creation_date
    if metadata:
        doc.set_metadata(metadata)

    if encrypt_password:
        pdf_bytes = doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            user_pw=encrypt_password,
            owner_pw=encrypt_password,
        )
    else:
        pdf_bytes = doc.tobytes()

    doc.close()
    return pdf_bytes
