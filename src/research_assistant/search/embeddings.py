"""Configurable embedding providers (local ONNX, Gemini API, and deterministic hash)."""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence
from typing import Protocol

import httpx

from research_assistant.search.exceptions import EmbeddingError

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
        "in", "is", "it", "its", "of", "on", "that", "the", "to", "was", "were",
        "what", "when", "where", "which", "who", "will", "with",
    }
)


class EmbeddingProvider(Protocol):
    """Protocol for text embedding backends."""

    @property
    def name(self) -> str:
        """Human-readable provider identifier."""

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of document texts."""

    def embed_query(self, query: str) -> list[float]:
        """Embed a single search query."""


class HashEmbeddingProvider:
    """Lightweight deterministic n-gram projection embeddings for offline/test use."""

    def __init__(self, dimensions: int = 512) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive.")
        self._dimensions = dimensions

    @property
    def name(self) -> str:
        return f"hash-{self._dimensions}"

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self._dimensions
        tokens = [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS]
        if not tokens:
            return vec

        # Include unigrams and bigrams for better lexical-semantic matching.
        features = list(tokens) + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
        for feat in features:
            digest = hashlib.sha256(feat.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self._dimensions
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._embed_one(query)


class LocalOnnxEmbeddingProvider:
    """Local CPU embedding provider backed by ChromaDB's ONNX MiniLM-L6-v2 function."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model_name = model_name
        self._fn = None

    @property
    def name(self) -> str:
        return f"local:{self._model_name}"

    def _get_fn(self):
        if self._fn is None:
            try:
                from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

                self._fn = DefaultEmbeddingFunction()
            except Exception as exc:
                raise EmbeddingError(
                    "Failed to initialize local ONNX embedding function."
                ) from exc
        return self._fn

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            fn = self._get_fn()
            embeddings = fn(list(texts))
            return [[float(x) for x in vec] for vec in embeddings]
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError("Local embedding generation failed.") from exc

    def embed_query(self, query: str) -> list[float]:
        result = self.embed_documents([query])
        return result[0]


class GeminiEmbeddingProvider:
    """Embedding provider using Google Gemini's free-tier embedContent endpoint."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-embedding-001",
        timeout_seconds: float = 30.0,
    ) -> None:
        if not api_key:
            raise EmbeddingError("LLM_API_KEY is required for Gemini embeddings.")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds

    @property
    def name(self) -> str:
        return f"gemini:{self._model}"

    def _embed_single(self, text: str, task_type: str) -> list[float]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:embedContent"
        )
        payload = {
            "model": f"models/{self._model}",
            "content": {"parts": [{"text": text}]},
            "taskType": task_type,
        }
        try:
            response = httpx.post(
                url, headers={"x-goog-api-key": self._api_key}, json=payload, timeout=self._timeout
            )
            response.raise_for_status()
            data = response.json()
            values = data["embedding"]["values"]
            return [float(v) for v in values]
        except Exception as exc:
            raise EmbeddingError("Gemini embedding request failed.") from exc

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_single(t, "RETRIEVAL_DOCUMENT") for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._embed_single(query, "RETRIEVAL_QUERY")


def create_embedding_provider(
    provider: str,
    *,
    model: str = "all-MiniLM-L6-v2",
    api_key: str | None = None,
) -> EmbeddingProvider:
    """Instantiate an EmbeddingProvider from configuration."""
    normalized = provider.strip().lower()
    if normalized == "hash":
        return HashEmbeddingProvider()
    if normalized == "local":
        return LocalOnnxEmbeddingProvider(model_name=model)
    if normalized == "gemini":
        return GeminiEmbeddingProvider(
            api_key=api_key or "",
            model=model if model != "all-MiniLM-L6-v2" else "gemini-embedding-001",
        )
    raise EmbeddingError(f"Unsupported embedding provider: '{provider}'.")
