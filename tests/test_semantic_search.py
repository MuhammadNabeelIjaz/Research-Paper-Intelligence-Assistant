"""Unit and integration tests for embeddings, ChromaDB vector store, and semantic search."""

from __future__ import annotations

from pathlib import Path

import pytest

from research_assistant.chunking import ChunkRepository, ChunkingService, DocumentNotReadyError
from research_assistant.database import DatabaseManager
from research_assistant.documents import (
    DocumentNotFoundError,
    DocumentRepository,
    DocumentService,
    DocumentStatus,
    ExtractedPage,
    ExtractionResult,
)
from research_assistant.search import (
    ChromaVectorStore,
    HashEmbeddingProvider,
    SearchService,
    create_embedding_provider,
)
from tests.conftest import build_pdf_bytes


def _setup(tmp_path: Path):
    db = DatabaseManager(tmp_path / "app.db")
    db.initialize()
    doc_repo = DocumentRepository(db)
    doc_service = DocumentService(
        repository=doc_repo,
        storage_dir=tmp_path / "pdfs",
        max_pdf_size_bytes=10 * 1024 * 1024,
    )
    chunk_repo = ChunkRepository(db)
    chunk_service = ChunkingService(doc_repo, chunk_repo, chunk_size=400, chunk_overlap=50)
    embeddings = HashEmbeddingProvider(dimensions=256)
    vector_store = ChromaVectorStore(tmp_path / "chroma")
    search_service = SearchService(doc_repo, chunk_service, embeddings, vector_store)
    return doc_repo, doc_service, chunk_service, vector_store, search_service


def test_hash_embedding_provider_deterministic_and_normalized() -> None:
    """Verify HashEmbeddingProvider produces normalized deterministic vectors."""
    provider = create_embedding_provider("hash")
    v1 = provider.embed_query("transformer attention mechanism")
    v2 = provider.embed_query("transformer attention mechanism")
    assert v1 == v2
    assert len(v1) == 512
    norm = sum(x * x for x in v1) ** 0.5
    assert pytest.approx(norm, abs=1e-6) == 1.0


def test_index_and_semantic_search_across_multiple_papers(tmp_path: Path) -> None:
    """Verify indexing multiple PDFs ranks relevant passages with accurate citations."""
    _, doc_service, _, vector_store, search_service = _setup(tmp_path)

    pdf_a = build_pdf_bytes(
        pages=[
            "1. Introduction\nTransformer neural networks use self-attention for sequence modeling.",
            "2. Experiments\nEvaluated on WMT translation benchmarks with BLEU score 28.4.",
        ],
        title="Attention Is All You Need",
        author="Vaswani et al.",
        heading="1. Introduction",
    )
    pdf_b = build_pdf_bytes(
        pages=[
            "1. Overview\nCRISPR-Cas9 genome editing targets specific DNA sequences in cells.",
        ],
        title="CRISPR Genome Editing",
        author="Doudna et al.",
        heading="1. Overview",
    )

    doc_a = doc_service.upload_pdf("attention.pdf", pdf_a).document
    doc_b = doc_service.upload_pdf("crispr.pdf", pdf_b).document

    idx_a = search_service.index_document(doc_a.id)
    idx_b = search_service.index_document(doc_b.id)

    assert idx_a.indexed_count >= 1
    assert idx_b.indexed_count >= 1
    assert vector_store.count() == idx_a.indexed_count + idx_b.indexed_count

    results = search_service.search("self-attention BLEU translation sequences", top_k=2)  # "sequences" occurs in both (S14-B14)
    assert len(results) == 2
    assert results[0].document_id == doc_a.id
    assert results[0].title == "Attention Is All You Need"
    assert results[0].page_start >= 1


def test_search_filtering_by_document_ids_and_year(tmp_path: Path) -> None:
    """Verify semantic search filters by selected document_ids and publication year."""
    doc_repo, _, _, _, search_service = _setup(tmp_path)

    doc_repo.create_document(
        doc_id="d1",
        filename="p1.pdf",
        file_path=str(tmp_path / "p1.pdf"),
        sha256="h1",
        file_size_bytes=100,
    )
    doc_repo.save_extraction(
        "d1",
        ExtractionResult(
            page_count=1,
            title="Paper 2022",
            authors="A",
            year=2022,
            pages=[ExtractedPage(1, "Quantum error correction codes.", [])],
        ),
    )

    doc_repo.create_document(
        doc_id="d2",
        filename="p2.pdf",
        file_path=str(tmp_path / "p2.pdf"),
        sha256="h2",
        file_size_bytes=100,
    )
    doc_repo.save_extraction(
        "d2",
        ExtractionResult(
            page_count=1,
            title="Paper 2024",
            authors="B",
            year=2024,
            pages=[ExtractedPage(1, "Quantum error correction decoders.", [])],
        ),
    )

    search_service.index_document("d1")
    search_service.index_document("d2")

    only_d2 = search_service.search("quantum error correction", document_ids=["d2"])
    assert len(only_d2) == 1
    assert only_d2[0].document_id == "d2"

    only_2022 = search_service.search("quantum error correction", year=2022)
    assert len(only_2022) == 1
    assert only_2022[0].document_id == "d1"
    assert only_2022[0].year == 2022


def test_remove_document_and_ready_guard(tmp_path: Path) -> None:
    """Verify removing a document clears its vectors and non-READY docs cannot be indexed."""
    doc_repo, doc_service, _, vector_store, search_service = _setup(tmp_path)
    doc = doc_service.upload_pdf("paper.pdf", build_pdf_bytes(pages=["Graph neural networks."])).document

    search_service.index_document(doc.id)
    assert vector_store.count() >= 1

    search_service.remove_document(doc.id)
    assert vector_store.count() == 0

    doc_repo.update_status(doc.id, DocumentStatus.FAILED, "err")
    with pytest.raises(DocumentNotReadyError):
        search_service.index_document(doc.id)

    with pytest.raises(DocumentNotFoundError):
        search_service.index_document("non-existent")


def test_search_empty_query_raises(tmp_path: Path) -> None:
    """Verify blank search queries raise ValueError."""
    _, _, _, _, search_service = _setup(tmp_path)
    with pytest.raises(ValueError, match="must not be empty"):
        search_service.search("   ")


@pytest.mark.integration
def test_local_onnx_embedding_provider_dimensions_and_semantic_ranking() -> None:
    """Verify real LocalOnnxEmbeddingProvider outputs 384-dim normalized vectors and ranks semantically."""
    provider = create_embedding_provider("local")
    docs = provider.embed_documents(
        [
            "Scaled dot-product attention computes compatibility of queries and keys.",
            "Titanium alloys have high tensile strength and melting point above 1600C.",
        ]
    )
    query = provider.embed_query("How does self-attention work in transformers?")

    assert len(docs) == 2
    assert len(docs[0]) == 384
    assert len(query) == 384
    assert pytest.approx(sum(x * x for x in docs[0]) ** 0.5, abs=1e-4) == 1.0
    assert pytest.approx(sum(x * x for x in query) ** 0.5, abs=1e-4) == 1.0

    sim_attn = sum(a * b for a, b in zip(docs[0], query))
    sim_metal = sum(a * b for a, b in zip(docs[1], query))
    assert sim_attn > sim_metal
