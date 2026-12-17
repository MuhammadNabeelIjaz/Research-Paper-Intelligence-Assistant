"""Exceptions for embeddings, vector store, and semantic search."""

from __future__ import annotations


class SearchError(Exception):
    """Base exception for search and indexing errors."""


class EmbeddingError(SearchError):
    """Raised when generating text embeddings fails."""


class VectorStoreError(SearchError):
    """Raised when vector store operations fail."""


class DocumentNotIndexedError(SearchError):
    """Raised when a request is scoped to a document whose vectors are missing (HTTP 409)."""
