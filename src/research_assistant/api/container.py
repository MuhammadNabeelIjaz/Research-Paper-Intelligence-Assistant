"""Application service container wiring for the FastAPI backend."""

from __future__ import annotations

import os

from dataclasses import dataclass

from research_assistant.documents.quarantine import Quarantine
from research_assistant.rag.llm import GroundedExtractiveFallbackProvider
from research_assistant.rag.verifier import LLMClaimVerifier
from research_assistant.chunking import ChunkRepository, ChunkingService
from research_assistant.core.config import Settings, get_settings
from research_assistant.core.logging_config import configure_logging
from research_assistant.database import DatabaseManager
from research_assistant.documents import DocumentRepository, DocumentService
from research_assistant.rag import LLMProvider, RAGService, create_llm_provider
from research_assistant.search import (
    ChromaVectorStore,
    EmbeddingProvider,
    SearchService,
    create_embedding_provider,
)


@dataclass(frozen=True)
class AppContainer:
    """Dependency container holding initialized services and repositories."""

    settings: Settings
    db: DatabaseManager
    doc_repo: DocumentRepository
    doc_service: DocumentService
    chunk_repo: ChunkRepository
    chunk_service: ChunkingService
    embedding_provider: EmbeddingProvider
    vector_store: ChromaVectorStore
    search_service: SearchService
    llm_provider: LLMProvider
    rag_service: RAGService


def _positive_env(name: str, default: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value <= 0:
        raise ValueError(f"{name} must be greater than 0.")
    return value


def build_container(
    settings: Settings | None = None,
    *,
    embedding_provider: EmbeddingProvider | None = None,
    llm_provider: LLMProvider | None = None,
) -> AppContainer:
    """Initialize database, storage, search, and RAG services."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    db = DatabaseManager(cfg.db_path)
    db.initialize()

    doc_repo = DocumentRepository(db)
    doc_service = DocumentService(
        repository=doc_repo,
        storage_dir=cfg.pdf_storage_dir,
        max_pdf_size_bytes=cfg.max_pdf_size_bytes,
        quarantine=Quarantine(
            cfg.data_dir / "quarantine",
            max_bytes=_positive_env("QUARANTINE_MAX_MB", 200) * 1024 * 1024,
            max_files=_positive_env("QUARANTINE_MAX_FILES", 100),
        ),
    )
    chunk_repo = ChunkRepository(db)
    chunk_service = ChunkingService(
        document_repository=doc_repo,
        chunk_repository=chunk_repo,
        chunk_size=cfg.chunk_size,
        chunk_overlap=cfg.chunk_overlap,
    )

    emb = embedding_provider or create_embedding_provider(
        cfg.embedding_provider,
        model=cfg.embedding_model,
        api_key=cfg.llm_api_key,
    )
    vector_store = ChromaVectorStore(cfg.chroma_persist_dir)
    search_service = SearchService(doc_repo, chunk_service, emb, vector_store)

    llm = llm_provider or create_llm_provider(
        cfg.llm_provider,
        api_key=cfg.llm_api_key,
        model=cfg.llm_model,
        base_url=cfg.llm_base_url,
    )
    verifier = None
    if cfg.grounding_verifier == "llm" and not isinstance(llm, GroundedExtractiveFallbackProvider):
        judge = llm
        if cfg.verifier_llm_provider:
            judge = create_llm_provider(
                cfg.verifier_llm_provider,
                api_key=cfg.verifier_llm_api_key,
                model=cfg.verifier_llm_model,
                base_url=cfg.verifier_llm_base_url,
            )
            if isinstance(judge, GroundedExtractiveFallbackProvider):
                raise ValueError("VERIFIER_LLM_PROVIDER must be a real model provider.")
        verifier = LLMClaimVerifier(judge)
    rag_service = RAGService(doc_repo, chunk_service, search_service, llm, verifier)

    return AppContainer(
        settings=cfg,
        db=db,
        doc_repo=doc_repo,
        doc_service=doc_service,
        chunk_repo=chunk_repo,
        chunk_service=chunk_service,
        embedding_provider=emb,
        vector_store=vector_store,
        search_service=search_service,
        llm_provider=llm,
        rag_service=rag_service,
    )
