"""Persistent ChromaDB vector store for document chunk embeddings."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import chromadb
import numpy as np

from research_assistant.chunking.models import DocumentChunk
from research_assistant.documents.models import Document
from research_assistant.search.exceptions import IndexCompatibilityError, VectorStoreError
from research_assistant.search.models import SearchResult

logger = logging.getLogger(__name__)

# D8-01: HNSW can miss the best chunk, so candidate sets up to this size are ranked exactly
# (about 0.4 s at the limit). Larger sets use HNSW with a wide candidate pool: not guaranteed.
EXACT_SEARCH_LIMIT = 10_000
_PAGE_SIZE = 5_000  # one huge get() fails in SQLite with "too many SQL variables"
_MIN_CANDIDATES = 2_000


class ChromaVectorStore:
    """Manages a persistent ChromaDB collection for research paper chunks."""

    COLLECTION_NAME = "research_papers"

    def __init__(self, persist_dir: Path) -> None:
        self._persist_dir = persist_dir
        self._client = None
        self._collection = None

    def _get_collection(self):
        if self._collection is None:
            try:
                self._persist_dir.mkdir(parents=True, exist_ok=True)
                self._client = chromadb.PersistentClient(path=str(self._persist_dir))
                self._collection = self._client.get_or_create_collection(
                    name=self.COLLECTION_NAME,
                    metadata={"hnsw:space": "cosine"},
                )
            except Exception as exc:
                raise VectorStoreError("Failed to initialize ChromaDB vector store.") from exc
        return self._collection

    def upsert_chunks(
        self,
        document: Document,
        chunks: Sequence[DocumentChunk],
        embeddings: Sequence[list[float]],
    ) -> int:
        """Upsert all current chunks, then delete the document's stale vectors.

        Nothing is deleted unless the new vectors were written (D7-01)."""
        if len(chunks) != len(embeddings):
            raise VectorStoreError("Chunks and embeddings count mismatch.")

        collection = self._get_collection()
        if not chunks:
            self.delete_by_document(document.id)
            return 0
        self._require_compatible(len(embeddings[0]))

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []
        for chunk in chunks:
            if not chunk.id:
                raise VectorStoreError("Persisted chunk must have an id before indexing.")
            ids.append(chunk.id)
            documents.append(chunk.text)
            meta: dict[str, Any] = {
                "document_id": document.id,
                "chunk_index": chunk.chunk_index,
                "filename": document.filename,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
            }
            if document.title is not None:
                meta["title"] = document.title
            if document.year is not None:
                meta["year"] = document.year
            if chunk.section is not None:
                meta["section"] = chunk.section
            meta["kind"] = getattr(chunk, "kind", "body")
            metadatas.append(meta)

        try:
            vectors = list(embeddings)
            step = self._client.get_max_batch_size()  # D10-07
            for i in range(0, len(ids), step):
                collection.upsert(
                    ids=ids[i:i + step],
                    embeddings=vectors[i:i + step],
                    documents=documents[i:i + step],
                    metadatas=metadatas[i:i + step],
                )
        except Exception as exc:
            if "dimension" in str(exc).lower():
                # An emptied collection keeps its old dimension and cannot be probed beforehand.
                raise IndexCompatibilityError(_incompatible_message(None, len(embeddings[0]))) from exc
            raise VectorStoreError("Failed to upsert chunks into ChromaDB.") from exc

        try:
            current = set(ids)
            stored = collection.get(where={"document_id": document.id}, include=[])["ids"]
            stale = [i for i in stored if i not in current]
            if stale:
                collection.delete(ids=stale)
        except Exception as exc:
            raise VectorStoreError("Failed to remove stale vectors from ChromaDB.") from exc
        return len(ids)

    def count_by_document(self, document_id: str) -> int:
        """Return how many vectors are stored for one document."""
        collection = self._get_collection()
        try:
            return len(collection.get(where={"document_id": document_id}, include=[])["ids"])
        except Exception as exc:
            raise VectorStoreError("Failed to read document vectors from ChromaDB.") from exc

    def dimension(self) -> int | None:
        """Return the dimension of the stored vectors, or None when the store is empty."""
        collection = self._get_collection()
        try:
            got = collection.get(limit=1, include=["embeddings"])
            return len(got["embeddings"][0]) if got["ids"] else None
        except Exception as exc:
            raise VectorStoreError("Failed to inspect the ChromaDB vector store.") from exc

    def _require_compatible(self, dimension: int) -> None:
        stored = self.dimension()
        if stored is not None and stored != dimension:
            raise IndexCompatibilityError(_incompatible_message(stored, dimension))

    def update_document_metadata(self, document: Document) -> int:
        """Re-sync title/year metadata of a document's existing vectors (after a metadata refresh)."""
        collection = self._get_collection()
        try:
            got = collection.get(where={"document_id": document.id}, include=["metadatas"])
            ids = got.get("ids") or []
            if not ids:
                return 0
            new_metas = []
            for meta in got.get("metadatas") or []:
                meta = dict(meta)
                for key, value in (("title", document.title), ("year", document.year)):
                    if value is None:
                        meta.pop(key, None)
                    else:
                        meta[key] = value
                new_metas.append(meta)
            collection.update(ids=ids, metadatas=new_metas)
            return len(ids)
        except Exception as exc:
            raise VectorStoreError("Failed to update vector metadata in ChromaDB.") from exc

    def delete_by_document(self, document_id: str) -> None:
        """Remove all vector entries belonging to document_id."""
        collection = self._get_collection()
        try:
            collection.delete(where={"document_id": document_id})
        except Exception as exc:
            raise VectorStoreError("Failed to delete document vectors from ChromaDB.") from exc

    def count(self) -> int:
        """Return total number of indexed chunk vectors."""
        collection = self._get_collection()
        try:
            return int(collection.count())
        except Exception as exc:
            raise VectorStoreError("Failed to count vectors in ChromaDB.") from exc

    def query(
        self,
        query_embedding: list[float],
        *,
        top_k: int = 5,
        document_ids: Sequence[str] | None = None,
        year: int | None = None,
        include_references: bool = False,
    ) -> list[SearchResult]:
        """Query similar chunks with optional paper and year filters.

        Reference-list chunks (metadata kind='references') are skipped unless ``include_references``.
        Vectors indexed before Stage 6 have no ``kind`` and are treated as body text."""
        if top_k <= 0:
            raise ValueError("top_k must be positive.")

        collection = self._get_collection()
        total = self.count()
        if total == 0:
            return []
        self._require_compatible(len(query_embedding))

        clauses: list[dict[str, Any]] = []
        if document_ids:
            unique_ids = list(dict.fromkeys(document_ids))
            if len(unique_ids) == 1:
                clauses.append({"document_id": unique_ids[0]})
            else:
                clauses.append({"document_id": {"$in": unique_ids}})
        if year is not None:
            clauses.append({"year": year})

        where: dict[str, Any] | None = None
        if len(clauses) == 1:
            where = clauses[0]
        elif len(clauses) > 1:
            where = {"$and": clauses}

        n_results = min(top_k, total)
        try:
            raw = self._nearest(collection, query_embedding, n_results, where, total)
        except Exception as exc:
            raise VectorStoreError("ChromaDB similarity query failed.") from exc

        ids_list = (raw.get("ids") or [[]])[0]
        docs_list = (raw.get("documents") or [[]])[0]
        metas_list = (raw.get("metadatas") or [[]])[0]
        dists_list = (raw.get("distances") or [[]])[0]

        results: list[SearchResult] = []
        for chunk_id, text, meta, distance in zip(ids_list, docs_list, metas_list, dists_list):
            if not include_references and meta.get("kind") == "references":
                continue
            # Chroma cosine distance is in [0, 2]; convert to similarity score in [-1, 1].
            score = round(1.0 - float(distance), 4)
            results.append(
                SearchResult(
                    chunk_id=str(chunk_id),
                    document_id=str(meta["document_id"]),
                    chunk_index=int(meta["chunk_index"]),
                    filename=str(meta.get("filename", "")),
                    title=meta.get("title"),
                    year=int(meta["year"]) if meta.get("year") is not None else None,
                    page_start=int(meta["page_start"]),
                    page_end=int(meta["page_end"]),
                    section=meta.get("section"),
                    text=str(text),
                    score=score,
                )
            )
        return results

    def _nearest(
        self,
        collection,
        query_embedding: list[float],
        n_results: int,
        where: dict[str, Any] | None,
        total: int,
    ) -> dict[str, Any]:
        """Return the nearest chunks by cosine distance, shaped like ``Collection.query``."""
        exact = total <= EXACT_SEARCH_LIMIT or (
            where is not None
            and len(collection.get(where=where, include=[], limit=EXACT_SEARCH_LIMIT + 1)["ids"])
            <= EXACT_SEARCH_LIMIT
        )
        if not exact:
            raw = collection.query(
                query_embeddings=[query_embedding],
                n_results=min(total, max(n_results * 10, _MIN_CANDIDATES)),
                where=where,
                include=["documents", "metadatas", "distances"],
            )
            return {
                key: [(raw.get(key) or [[]])[0][:n_results]]
                for key in ("ids", "documents", "metadatas", "distances")
            }

        ids: list[str] = []
        distances: list[float] = []
        query = np.asarray(query_embedding, dtype=np.float64)
        query_norm = np.linalg.norm(query)
        offset = 0
        while True:
            page = collection.get(where=where, include=["embeddings"], limit=_PAGE_SIZE, offset=offset)
            if not page["ids"]:
                break
            vectors = np.asarray(page["embeddings"], dtype=np.float64)
            norms = np.linalg.norm(vectors, axis=1) * query_norm
            similarity = np.divide(vectors @ query, norms, out=np.zeros(len(norms)), where=norms > 0)
            ids.extend(page["ids"])
            distances.extend((1.0 - similarity).tolist())
            offset += len(page["ids"])
        if not ids:
            return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

        best = dict(sorted(zip(ids, distances), key=lambda pair: (pair[1], pair[0]))[:n_results])
        got = collection.get(ids=list(best), include=["documents", "metadatas"])
        # get() does not keep the requested order; ties are broken by paper position, not random id.
        rows = sorted(
            zip(got["ids"], got["documents"], got["metadatas"]),
            key=lambda r: (best[r[0]], str(r[2].get("filename", "")), r[2].get("chunk_index", 0), r[0]),
        )
        return {
            "ids": [[r[0] for r in rows]],
            "documents": [[r[1] for r in rows]],
            "metadatas": [[r[2] for r in rows]],
            "distances": [[best[r[0]] for r in rows]],
        }


def _incompatible_message(stored: int | None, current: int) -> str:
    old = f"{stored}-dimensional" if stored else "differently sized"
    return (
        f"Vector index is incompatible with the embedding provider: the index holds {old} vectors, "
        f"the provider produces {current}. Nothing was deleted. Restore the previous EMBEDDING_PROVIDER, "
        "or set CHROMA_PERSIST_DIR to a new empty folder and run POST /documents/reindex."
    )
