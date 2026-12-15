"""Application service for indexing papers and running semantic search."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence

from research_assistant.chunking.service import ChunkingService
from research_assistant.documents.exceptions import DocumentNotFoundError
from research_assistant.documents.repository import DocumentRepository
from research_assistant.search.embeddings import EmbeddingProvider
from research_assistant.search.models import IndexResult, SearchResult
from research_assistant.search.vector_store import ChromaVectorStore

logger = logging.getLogger(__name__)


class SearchService:
    """Coordinates chunk embedding, ChromaDB indexing, and semantic search."""

    def __init__(
        self,
        document_repository: DocumentRepository,
        chunking_service: ChunkingService,
        embedding_provider: EmbeddingProvider,
        vector_store: ChromaVectorStore,
    ) -> None:
        self._doc_repo = document_repository
        self._chunking = chunking_service
        self._embeddings = embedding_provider
        self._store = vector_store

    def index_document(self, document_id: str, *, force: bool = False) -> IndexResult:
        """Ensure document is chunked, embed its chunks, and upsert into ChromaDB."""
        doc = self._doc_repo.get_by_id(document_id)
        if doc is None:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")

        chunk_result = self._chunking.chunk_document(document_id, force=force)
        chunks = chunk_result.chunks
        indexable = list(chunks)
        if not indexable:
            self._store.delete_by_document(document_id)
            return IndexResult(
                document_id=document_id,
                indexed_count=0,
                reused_chunks=chunk_result.reused_existing,
            )
        vectors = self._embeddings.embed_documents([c.text for c in indexable])
        indexed = self._store.upsert_chunks(doc, indexable, vectors)
        logger.info("Indexed %d chunks for document '%s' into vector store", indexed, document_id)
        return IndexResult(
            document_id=document_id,
            indexed_count=indexed,
            reused_chunks=chunk_result.reused_existing,
        )

    def remove_document(self, document_id: str) -> None:
        """Remove a document's vectors from the vector store."""
        self._store.delete_by_document(document_id)

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        document_ids: Sequence[str] | None = None,
        year: int | None = None,
    ) -> list[SearchResult]:
        """Search across indexed research papers using natural-language similarity."""
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Search query must not be empty.")

        query_vec = self._embeddings.embed_query(cleaned)
        # D8-03/D7-03: under hash embeddings a passage sharing no word with the query can only score through
        # bucket collisions, so it is dropped. Real embedding providers match by meaning and are not filtered.
        lexical = str(getattr(self._embeddings, "name", "")).startswith("hash-")
        fetch_k = 200 if lexical else min(max(top_k * 4, top_k), 200)
        raw = self._store.query(
            query_vec,
            top_k=fetch_k,
            document_ids=document_ids,
            year=year,
        )
        if lexical:
            raw = sharing_words(cleaned, raw)
        return raw[:top_k]


_NORM_RE = re.compile(r"[a-z0-9]+")


def sharing_words(query: str, hits: Sequence[SearchResult]) -> list[SearchResult]:
    """The hits that contain at least one non-stop-word of ``query``."""
    wanted = _content_words(query)
    return [hit for hit in hits if wanted & _content_words(hit.text)]


def _content_words(text: str) -> set[str]:
    """Stemmed words of ``text`` without stop words (numbers included)."""
    from research_assistant.rag.evidence import STOPWORDS, stem

    found = set()
    for word in _NORM_RE.findall(text.lower()):
        if word not in STOPWORDS:
            root = stem(word)
            # Lenient on purpose, so "sequence"/"sequences" and "study"/"studies" still count as shared.
            if len(root) > 3 and root[-1] in "ey":
                root = root[:-1] + ("i" if root[-1] == "y" else "")
            found.add(root)
    return found
