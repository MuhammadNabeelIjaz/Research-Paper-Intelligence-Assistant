"""Shared setup for the live evaluation scripts: a scratch data folder, a token-protected test client,
and the upload of the research papers through the real endpoint. Nothing here writes into the repository.
"""

from __future__ import annotations

import os
from pathlib import Path

RUN_TOKEN = "eval-run-token-" + "x" * 20


def configure_environment(work: Path, provider: str) -> None:
    work.mkdir(parents=True, exist_ok=True)
    os.environ.update({
        "DATA_DIR": str(work / "data"),
        "DB_PATH": str(work / "data" / "app.db"),
        "PDF_STORAGE_DIR": str(work / "data" / "pdfs"),
        "CHROMA_PERSIST_DIR": str(work / "data" / "chroma"),
        "EMBEDDING_PROVIDER": provider,
        "LLM_PROVIDER": "extractive",
        "APP_ENV": "development",
        "API_TOKEN": RUN_TOKEN,
    })


def build_client(work: Path, provider: str):
    configure_environment(work, provider)
    from fastapi.testclient import TestClient
    from research_assistant.api.app import create_app
    from research_assistant.api.container import build_container

    return TestClient(create_app(build_container()), base_url="http://127.0.0.1:8000",
                      headers={"Authorization": "Bearer " + RUN_TOKEN})


def upload_library(client, pdf_dir: Path) -> dict[str, str]:
    """Upload every PDF and return {document_id: paper number} from the NN_ filename prefix."""
    pdfs = sorted(pdf_dir.rglob("*.pdf"))
    response = client.post("/documents/upload", files=[("files", (p.name, p.read_bytes(), "application/pdf")) for p in pdfs],
                           params={"auto_index": "true"})
    response.raise_for_status()
    paper_of: dict[str, str] = {}
    for item in response.json()["results"]:
        if item.get("document"):
            paper_of[item["document"]["id"]] = item["filename"].split("_")[0].lstrip("0")
    return paper_of
