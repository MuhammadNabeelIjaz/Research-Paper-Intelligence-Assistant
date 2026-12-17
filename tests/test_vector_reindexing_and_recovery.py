"""Stage 14 Batch 1 regression tests: D7-01, D13-01, D12-03, E5-2."""

from pathlib import Path

import pymupdf
import pytest

from research_assistant.chunking import ChunkRepository, ChunkingService
from research_assistant.database import DatabaseManager
from research_assistant.documents import DocumentRepository, DocumentService
from research_assistant.documents.processor import extract_pdf_content
from research_assistant.search import ChromaVectorStore, SearchService
from research_assistant.search.embeddings import HashEmbeddingProvider
from research_assistant.search.exceptions import DocumentNotIndexedError, IndexCompatibilityError


class Env:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        db = DatabaseManager(tmp_path / "db.sqlite")
        db.initialize()
        self.repo = DocumentRepository(db)
        self.docs = DocumentService(self.repo, tmp_path / "pdfs", 10_000_000)
        self.chunks = ChunkingService(self.repo, ChunkRepository(db))
        self.store = ChromaVectorStore(tmp_path / "chroma")
        self.search = self.service(HashEmbeddingProvider(64))
        pdf = pymupdf.open()
        pdf.new_page().insert_text((72, 100), "Tidal gauges measure harbour water levels accurately.")
        self.id = self.docs.upload_pdfs([("a.pdf", pdf.tobytes())]).results[0].document.id
        self.search.index_document(self.id)

    def service(self, embeddings, store=None) -> SearchService:
        return SearchService(self.repo, self.chunks, embeddings, store or self.store)

    def snapshot(self):
        got = self.store._get_collection().get()
        return sorted(got["ids"]), [c.id for c in self.chunks.get_chunks(self.id)]


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return Env(tmp_path)


class _Broken(HashEmbeddingProvider):
    def embed_documents(self, texts):
        raise RuntimeError("provider down")


@pytest.mark.parametrize("provider", [_Broken(64), HashEmbeddingProvider(128)])
def test_failed_reindex_keeps_vectors_chunks_and_searchability(env: Env, provider) -> None:
    before = env.snapshot()
    with pytest.raises(Exception):
        env.service(provider).index_document(env.id, force=True)
    assert env.snapshot() == before
    doc = env.repo.get_by_id(env.id)
    assert doc.index_state == "indexed" and doc.index_error
    assert env.search.search("tidal gauges")


def test_successful_reindex_leaves_no_stale_vectors(env: Env) -> None:
    env.search.index_document(env.id, force=True)
    vector_ids, chunk_ids = env.snapshot()
    assert vector_ids == sorted(chunk_ids)


def test_dimension_mismatch_is_named(env: Env) -> None:
    with pytest.raises(IndexCompatibilityError, match="64-dimensional"):
        env.service(HashEmbeddingProvider(128)).search("tidal gauges")


def test_emptied_collection_with_other_dimension_is_named(env: Env) -> None:
    env.store.delete_by_document(env.id)
    with pytest.raises(IndexCompatibilityError):
        env.service(HashEmbeddingProvider(128)).index_document(env.id, force=True)


def test_lost_vector_store_is_reported_and_recoverable(env: Env) -> None:
    fresh = env.service(HashEmbeddingProvider(64), ChromaVectorStore(env.tmp / "new_chroma"))
    assert fresh.effective_index_state(env.repo.get_by_id(env.id)) == "index_missing"
    outcome = fresh.search_with_diagnostics("tidal gauges")
    assert outcome.results == [] and outcome.unindexed_document_ids == [env.id]
    assert "index_missing" in outcome.warnings[0]
    with pytest.raises(DocumentNotIndexedError):
        fresh.search("tidal gauges", document_ids=[env.id])
    fresh.index_document(env.id, force=True)
    assert fresh.search("tidal gauges")


def test_partly_lost_vectors_warn(env: Env) -> None:
    env.repo.set_index_state(env.id, "indexed", indexed_chunk_count=99)
    assert "incomplete" in env.search.search_with_diagnostics("tidal gauges").warnings[0]


def _pdf(tmp_path: Path, header, footer, body) -> object:
    pdf = pymupdf.open()
    for k in range(6):
        page = pdf.new_page()
        if header:
            page.insert_text((60, 40), header, fontsize=9)
        for n, (y, line) in enumerate(body(k)):
            page.insert_text((60, y), line, fontsize=11)
        if footer:
            page.insert_text((60, 800), footer, fontsize=9)
    pdf.save(tmp_path / "x.pdf")
    return extract_pdf_content(tmp_path / "x.pdf")


@pytest.mark.parametrize(
    "top,bottom",
    [(90, 126), (400, 420), (72, 790)],  # short page, mid-page, content running into both margins
)
def test_repeated_body_lines_are_kept(tmp_path: Path, top: int, bottom: int) -> None:
    def body(k):
        lines = [(y, f"Station {k} reading at position {y}.") for y in range(top + 18, bottom - 12, 18)]
        return [(top, "Calibration passed for this station."), *lines, (bottom, "No damage was observed.")]

    result = _pdf(tmp_path, None, None, body)
    text = "\n".join(p.text for p in result.pages)
    assert text.count("Calibration passed") == 6 and text.count("No damage") == 6


def test_real_running_header_and_footer_removed_and_reported(tmp_path: Path) -> None:
    result = _pdf(tmp_path, "Journal of Harbour Surveys", "Synthetic Publisher Footer",
                  lambda k: [(90, f"Body line about station {k}."), (108, f"More on station {k}.")])
    text = "\n".join(p.text for p in result.pages)
    assert "Journal of Harbour" not in text and "Publisher Footer" not in text
    assert any("Journal of Harbour Surveys" in w for w in result.warnings)


def test_two_line_footer_is_still_removed(tmp_path: Path) -> None:
    pdf = pymupdf.open()
    for k in range(6):
        page = pdf.new_page()
        page.insert_text((60, 100), f"Body line about station {k}.", fontsize=11)
        page.insert_text((60, 802), f"Page {k + 1}", fontsize=9)
        page.insert_text((60, 816), "Synthetic banner footer text", fontsize=9)
    pdf.save(tmp_path / "f.pdf")
    result = extract_pdf_content(tmp_path / "f.pdf")
    assert all("banner footer" not in p.text for p in result.pages)
