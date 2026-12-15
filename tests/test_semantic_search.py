"""Unit and integration tests for embedding providers."""

from __future__ import annotations

import pytest

from research_assistant.search import create_embedding_provider


def test_hash_embedding_provider_deterministic_and_normalized() -> None:
    """Verify HashEmbeddingProvider produces normalized deterministic vectors."""
    provider = create_embedding_provider("hash")
    v1 = provider.embed_query("transformer attention mechanism")
    v2 = provider.embed_query("transformer attention mechanism")
    assert v1 == v2
    assert len(v1) == 512
    norm = sum(x * x for x in v1) ** 0.5
    assert pytest.approx(norm, abs=1e-6) == 1.0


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
