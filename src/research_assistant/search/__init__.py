"""Embeddings, vector database, and semantic search package."""

from research_assistant.search.embeddings import (
    EmbeddingProvider,
    GeminiEmbeddingProvider,
    HashEmbeddingProvider,
    LocalOnnxEmbeddingProvider,
    create_embedding_provider,
)
from research_assistant.search.exceptions import (
    EmbeddingError,
    SearchError,
    VectorStoreError,
)
from research_assistant.search.models import IndexResult, SearchResult
from research_assistant.search.service import SearchService
from research_assistant.search.vector_store import ChromaVectorStore

__all__ = [
    "ChromaVectorStore",
    "EmbeddingError",
    "EmbeddingProvider",
    "GeminiEmbeddingProvider",
    "HashEmbeddingProvider",
    "IndexResult",
    "LocalOnnxEmbeddingProvider",
    "SearchError",
    "SearchResult",
    "SearchService",
    "VectorStoreError",
    "create_embedding_provider",
]
