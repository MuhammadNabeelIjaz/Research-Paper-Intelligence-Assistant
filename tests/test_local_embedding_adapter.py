"""Offline tests for LocalOnnxEmbeddingProvider with a stand-in for ChromaDB's model function.

They cover the provider's own logic only. The real MiniLM model is checked by the
integration test in test_semantic_search.py.
"""

from __future__ import annotations

import numpy as np
import pytest
from chromadb.utils import embedding_functions

from research_assistant.search.embeddings import LocalOnnxEmbeddingProvider
from research_assistant.search.exceptions import EmbeddingError


class _FakeModel:
    created = 0

    def __init__(self) -> None:
        type(self).created += 1

    def __call__(self, texts: list[str]) -> list[np.ndarray]:
        return [np.array([len(text), 1], dtype=np.float32) for text in texts]


@pytest.fixture
def fake_model(monkeypatch: pytest.MonkeyPatch) -> type[_FakeModel]:
    _FakeModel.created = 0
    monkeypatch.setattr(embedding_functions, "DefaultEmbeddingFunction", _FakeModel)
    return _FakeModel


def test_returns_plain_floats_in_input_order_and_loads_model_once(fake_model) -> None:
    provider = LocalOnnxEmbeddingProvider()

    docs = provider.embed_documents(["ab", "abcd"])
    query = provider.embed_query("abc")

    assert docs == [[2.0, 1.0], [4.0, 1.0]]
    assert query == [3.0, 1.0]
    assert all(type(value) is float for vector in [*docs, query] for value in vector)
    assert fake_model.created == 1


def test_empty_input_does_not_load_the_model(fake_model) -> None:
    assert LocalOnnxEmbeddingProvider().embed_documents([]) == []
    assert fake_model.created == 0


def test_model_download_failure_becomes_embedding_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def offline_model():
        def call(texts):
            raise ConnectionError("model download failed")

        return call

    monkeypatch.setattr(embedding_functions, "DefaultEmbeddingFunction", offline_model)

    with pytest.raises(EmbeddingError, match="Local embedding generation failed"):
        LocalOnnxEmbeddingProvider().embed_query("anything")
