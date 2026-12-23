"""Application service for document chunk generation, retrieval, and deletion."""

from __future__ import annotations

import logging

from research_assistant.chunking.chunker import chunk_pages, validate_chunk_config
from research_assistant.chunking.exceptions import DocumentNotReadyError
from research_assistant.chunking.models import ChunkingResult, DocumentChunk
from research_assistant.chunking.repository import ChunkRepository
from research_assistant.documents.exceptions import DocumentNotFoundError
from research_assistant.documents.models import Document, DocumentStatus
from research_assistant.documents.repository import DocumentRepository

logger = logging.getLogger(__name__)


class ChunkingService:
    """Coordinates READY document validation, chunk generation, and persistence."""

    def __init__(
        self,
        document_repository: DocumentRepository,
        chunk_repository: ChunkRepository,
        chunk_size: int = 1000,
        chunk_overlap: int = 150,
    ) -> None:
        validate_chunk_config(chunk_size, chunk_overlap)
        self._doc_repo = document_repository
        self._chunk_repo = chunk_repository
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap

    def _require_ready_document(self, document_id: str) -> Document:
        doc = self._doc_repo.get_by_id(document_id)
        if doc is None:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")
        if doc.status != DocumentStatus.READY:
            raise DocumentNotReadyError(
                f"Document '{document_id}' is not READY for chunking (status={doc.status.value})."
            )
        return doc

    def chunk_document(self, document_id: str, *, force: bool = False) -> ChunkingResult:
        """Generate and persist chunks for a READY document, or reuse existing when force=False."""
        if not force:
            expected_updated_at, existing = self._chunk_repo.get_by_document_if_ready(document_id)
            if existing:
                logger.debug(
                    "Reusing %d existing chunks for document '%s'",
                    len(existing),
                    document_id,
                )
                return ChunkingResult(
                    document_id=document_id,
                    chunks=existing,
                    reused_existing=True,
                )
        else:
            doc = self._require_ready_document(document_id)
            expected_updated_at = doc.updated_at

        pages = self._doc_repo.get_pages(document_id)
        generated = chunk_pages(
            document_id,
            pages,
            chunk_size=self._chunk_size,
            chunk_overlap=self._chunk_overlap,
        )
        persisted = self._chunk_repo.replace_chunks(
            document_id,
            generated,
            expected_updated_at=expected_updated_at,
        )
        logger.info("Persisted %d chunks for document '%s'", len(persisted), document_id)
        return ChunkingResult(
            document_id=document_id,
            chunks=persisted,
            reused_existing=False,
        )

    def get_chunks(self, document_id: str) -> list[DocumentChunk]:
        """Return persisted chunks for a READY document ordered by chunk_index."""
        _, chunks = self._chunk_repo.get_by_document_if_ready(document_id)
        return chunks

    def restore_chunks(self, document_id: str, chunks: list[DocumentChunk]) -> None:
        """Put back an earlier chunk set, keeping its ids so it still matches the stored vectors."""
        self._chunk_repo.replace_chunks(document_id, chunks, keep_ids=True)

    def delete_chunks(self, document_id: str) -> int:
        """Delete persisted chunks for an existing document."""
        doc = self._doc_repo.get_by_id(document_id)
        if doc is None:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")
        return self._chunk_repo.delete_by_document(document_id)
