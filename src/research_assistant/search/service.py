"""Application service for indexing papers and running semantic search."""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Sequence

from research_assistant.chunking.service import ChunkingService
from research_assistant.documents.exceptions import DocumentNotFoundError
from research_assistant.documents.models import DocumentStatus
from research_assistant.documents.repository import DocumentRepository
from research_assistant.search.embeddings import EmbeddingProvider
from research_assistant.chunking.exceptions import DocumentNotReadyError
from research_assistant.search.exceptions import DocumentNotIndexedError, VectorStoreError
from research_assistant.search.models import IndexResult, SearchOutcome, SearchResult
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
        # D14-01: indexing and deletion must not overlap, or vectors can be written back after a delete.
        self.write_lock = threading.RLock()

    def index_document(self, document_id: str, *, force: bool = False) -> IndexResult:
        """Index one document while holding the write lock (D14-01). See ``_index_document``."""
        with self.write_lock:
            return self._index_document(document_id, force=force)

    def _index_document(self, document_id: str, *, force: bool = False) -> IndexResult:
        """Ensure document is chunked, embed its chunks, and upsert into ChromaDB.

        The outcome is always recorded on the document (``index_state``): ``indexed``, ``no_chunks`` or
        ``index_failed`` (F8). Failures are re-raised so callers can react, but they are no longer lost.
        """
        doc = self._doc_repo.get_by_id(document_id)
        if doc is None:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")

        previous_vectors = 0
        previous_chunks = []
        try:
            previous_vectors = self._store.count_by_document(document_id)
            if force and previous_vectors:
                previous_chunks = self._chunking.get_chunks(document_id) if doc.status == DocumentStatus.READY else []
            chunk_result = self._chunking.chunk_document(document_id, force=force)
            chunks = chunk_result.chunks
            indexable = list(chunks)
            if not indexable:
                self._store.delete_by_document(document_id)
                self._doc_repo.set_index_state(document_id, "no_chunks", indexed_chunk_count=0)
                return IndexResult(
                    document_id=document_id,
                    indexed_count=0,
                    reused_chunks=chunk_result.reused_existing,
                )
            vectors = self._embeddings.embed_documents([c.text for c in indexable])
            indexed = self._store.upsert_chunks(doc, indexable, vectors)
        except Exception as exc:
            # D10-10: only this application's own messages are stored and returned by the API.
            if type(exc).__module__.startswith("research_assistant."):
                error = f"{type(exc).__name__}: {exc}"[:500]
            else:
                logger.exception("Indexing failed for document '%s'", document_id)
                error = "Indexing failed because of an internal error; see the server log."
            # D7-01: a failed re-index keeps the previous vectors, chunk rows and searchable state.
            if previous_chunks:
                self._chunking.restore_chunks(document_id, previous_chunks)
            if previous_vectors and doc.index_state in ("indexed", "unknown"):
                self._doc_repo.set_index_state(
                    document_id, doc.index_state, indexed_chunk_count=previous_vectors, error=error
                )
            else:
                self._doc_repo.set_index_state(document_id, "index_failed", indexed_chunk_count=0, error=error)
            raise
        self._doc_repo.set_index_state(document_id, "indexed", indexed_chunk_count=indexed)
        logger.info("Indexed %d chunks for document '%s' into vector store", indexed, document_id)
        return IndexResult(
            document_id=document_id,
            indexed_count=indexed,
            reused_chunks=chunk_result.reused_existing,
        )

    def refresh_vector_metadata(self, document_id: str) -> int:
        """Push the document's current title/year into its vectors (no re-embedding)."""
        doc = self._doc_repo.get_by_id(document_id)
        if doc is None:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")
        return self._store.update_document_metadata(doc)

    def remove_document(self, document_id: str) -> None:
        """Remove a document's vectors from the vector store."""
        self._store.delete_by_document(document_id)

    def effective_index_state(self, doc) -> str:
        """Check the recorded state against the vector store (D12-03). Read-only."""
        if doc.status != DocumentStatus.READY or doc.index_state not in ("indexed", "unknown"):
            return doc.index_state
        try:
            stored = self._store.count_by_document(doc.id)
        except VectorStoreError:
            logger.warning("Could not verify the vector index for document '%s'", doc.id, exc_info=True)
            return doc.index_state
        if stored == 0:
            return "index_missing"
        if doc.index_state == "indexed" and stored < (doc.indexed_chunk_count or 0):
            return "index_incomplete"
        return doc.index_state

    @staticmethod
    def _label(doc) -> str:
        return doc.title or doc.filename

    def resolve_scope(
        self, document_ids: Sequence[str] | None
    ) -> tuple[list[str], list[str], list[str]]:
        """Validate and resolve a document scope (F8/F9).

        Returns (searchable_ids, unindexed_ids, warnings). An explicit scope is validated strictly:
        unknown id -> DocumentNotFoundError (404); non-READY -> DocumentNotReadyError (409);
        READY but not indexed -> DocumentNotIndexedError (409). ``None`` or ``[]`` means the whole library.
        """
        docs = {d.id: d for d in self._doc_repo.list_all()}
        warnings: list[str] = []
        unindexed: list[str] = []
        if document_ids:
            unique = list(dict.fromkeys(document_ids))
            for doc_id in unique:
                doc = docs.get(doc_id)
                if doc is None:
                    raise DocumentNotFoundError(f"Document '{doc_id}' was not found.")
                if doc.status != DocumentStatus.READY:
                    raise DocumentNotReadyError(
                        f"Document '{doc_id}' is not READY (status={doc.status.value})."
                    )
                state = self.effective_index_state(doc)
                if state in _UNSEARCHABLE_STATES:
                    raise DocumentNotIndexedError(
                        f"Document '{doc_id}' is not indexed (index_state={state}"
                        + (f": {doc.index_error}" if doc.index_error else "")
                        + f"). Re-index it with POST /documents/{doc_id}/index?force=true."
                    )
                if state == "index_incomplete":
                    warnings.append(_incomplete_warning(self._label(doc)))
            return unique, [], warnings

        ready = [d for d in docs.values() if d.status == DocumentStatus.READY]
        states = {d.id: self.effective_index_state(d) for d in ready}
        searchable = sorted(d.id for d in ready if states[d.id] not in _UNSEARCHABLE_STATES)
        skipped = [d for d in ready if states[d.id] in _UNSEARCHABLE_STATES]
        warnings.extend(_incomplete_warning(self._label(d)) for d in ready if states[d.id] == "index_incomplete")
        if skipped:
            unindexed = sorted(d.id for d in skipped)
            names = "; ".join(f"{self._label(d)} ({states[d.id]})" for d in skipped[:5])
            more = f" (+{len(skipped) - 5} more)" if len(skipped) > 5 else ""
            warnings.append(
                f"{len(skipped)} paper(s) are in the library but not searchable because they are not indexed: "
                f"{names}{more}. Re-index with POST /documents/{{id}}/index?force=true."
            )
        return searchable, unindexed, warnings

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        document_ids: Sequence[str] | None = None,
        year: int | None = None,
    ) -> list[SearchResult]:
        """Search across indexed research papers using natural-language similarity."""
        return self.search_with_diagnostics(
            query, top_k=top_k, document_ids=document_ids, year=year
        ).results

    def search_with_diagnostics(
        self,
        query: str,
        *,
        top_k: int = 5,
        document_ids: Sequence[str] | None = None,
        year: int | None = None,
        include_references: bool | None = None,
        require_shared_word: bool = True,
    ) -> SearchOutcome:
        """Like :meth:`search` but also returns warnings (unindexed papers, unknown-year papers)."""
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Search query must not be empty.")

        scope_ids, unindexed, warnings = self.resolve_scope(document_ids)
        if year is not None and scope_ids:
            docs = {d.id: d for d in self._doc_repo.list_all()}
            no_year = [docs[i] for i in scope_ids if i in docs and docs[i].year is None]
            if no_year:
                warnings.append(
                    f"Year filter {year} excludes {len(no_year)} paper(s) whose publication year is unknown: "
                    + "; ".join(self._label(d) for d in no_year[:5])
                    + "."
                )
        if not scope_ids:
            return SearchOutcome([], warnings, unindexed)

        query_vec = self._embeddings.embed_query(cleaned)
        # D8-03/D7-03: under hash embeddings a passage sharing no word with the query can only score through
        # bucket collisions, so it is dropped. Real embedding providers match by meaning and are not filtered.
        lexical = require_shared_word and str(getattr(self._embeddings, "name", "")).startswith("hash-")
        fetch_k = 200 if lexical else min(max(top_k * 4, top_k), 200)
        if include_references is None:
            from research_assistant.rag.evidence import is_bibliographic_query

            include_references = is_bibliographic_query(cleaned)
        raw = self._store.query(
            query_vec,
            top_k=fetch_k,
            document_ids=scope_ids,
            year=year,
            include_references=include_references,
        )
        if lexical:
            raw = sharing_words(cleaned, raw)
        return SearchOutcome(_collapse_duplicates(raw, top_k), warnings, unindexed)


_UNSEARCHABLE_STATES = frozenset({"index_failed", "index_missing", "not_indexed", "no_chunks"})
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


def _incomplete_warning(label: str) -> str:
    return f"The search index for '{label}' is incomplete; results may miss passages. Re-index it."


def _collapse_duplicates(hits: Sequence[SearchResult], top_k: int) -> list[SearchResult]:
    """Keep the best hit per identical passage; list other documents that contain it (F6)."""
    out: list[SearchResult] = []
    index_by_key: dict[str, int] = {}
    for hit in hits:
        key = " ".join(_NORM_RE.findall(hit.text.lower()))
        if key in index_by_key:
            first = out[index_by_key[key]]
            if hit.document_id != first.document_id and hit.document_id not in first.also_in_documents:
                first.also_in_documents.append(hit.document_id)
            continue
        if len(out) >= top_k:
            continue
        index_by_key[key] = len(out)
        out.append(hit)
    return out
