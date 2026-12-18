"""D8-01: search must return the exact nearest chunks, not an approximate subset."""
import numpy as np
import pytest

from research_assistant.search import vector_store as vs


def _store(tmp_path, vectors, kinds=None, docs=None):
    store = vs.ChromaVectorStore(tmp_path)
    collection = store._get_collection()
    for start in range(0, len(vectors), 5000):
        rows = range(start, min(start + 5000, len(vectors)))
        collection.add(
            ids=[f"c{i:05d}" for i in rows],
            embeddings=[list(map(float, vectors[i])) for i in rows],
            documents=[f"text {i}" for i in rows],
            metadatas=[{"document_id": docs[i] if docs else "d", "chunk_index": i, "filename": "f.pdf",
                        "page_start": 1, "page_end": 1,
                        "kind": kinds[i] if kinds else "body"} for i in rows],
        )
    return store


def _near_tied(n=5000, dim=64):
    rng = np.random.default_rng(7)
    query = rng.standard_normal(dim)
    query /= np.linalg.norm(query)
    vectors = rng.standard_normal((n, dim))
    for i in range(8):  # close competitors, best first
        vectors[i * 100] = query + (0.30 + 0.002 * i) * rng.standard_normal(dim) / np.sqrt(dim)
    sims = vectors @ query / np.linalg.norm(vectors, axis=1)
    return query, vectors, [int(i) for i in np.argsort(-sims)], sims


def test_near_tied_neighbours_are_returned_in_exact_order(tmp_path, monkeypatch):
    query, vectors, order, sims = _near_tied()
    store = _store(tmp_path, vectors)
    # The approximate index must play no part at this size.
    monkeypatch.setattr(type(store._get_collection()), "query", lambda *a, **k: pytest.fail("HNSW used"))
    for top_k in (1, 3, 10):
        hits = store.query(list(query), top_k=top_k)
        assert [h.chunk_index for h in hits] == order[:top_k]
        assert [h.score for h in hits] == [round(float(sims[i]), 4) for i in order[:top_k]]


def test_empty_small_filtered_and_reference_cases(tmp_path):
    assert vs.ChromaVectorStore(tmp_path / "empty").query([1.0, 0.0]) == []
    store = _store(tmp_path / "s", [[1, 0], [0.9, 0.1], [0, 1], [0, 0]],
                   kinds=["references", "body", "body", "body"], docs=["a", "a", "b", "b"])
    assert [h.chunk_index for h in store.query([1.0, 0.0], top_k=10)] == [1, 2, 3]
    assert store.query([1.0, 0.0], top_k=1, include_references=True)[0].chunk_index == 0
    assert [h.chunk_index for h in store.query([1.0, 0.0], document_ids=["b"])] == [2, 3]
    assert store.query([1.0, 0.0], document_ids=["missing"]) == []
    with pytest.raises(ValueError):
        store.query([1.0, 0.0], top_k=0)


def test_paging_and_large_library_fallback(tmp_path, monkeypatch):
    query, vectors, order, _ = _near_tied(n=900)
    store = _store(tmp_path, vectors, docs=["a" if i < 50 else "b" for i in range(900)])
    monkeypatch.setattr(vs, "_PAGE_SIZE", 128)
    assert [h.chunk_index for h in store.query(list(query), top_k=5)] == order[:5]
    monkeypatch.setattr(vs, "EXACT_SEARCH_LIMIT", 100)
    assert store.query(list(query), top_k=1)[0].chunk_index == order[0]  # wide-pool HNSW
    small = store.query(list(query), top_k=3, document_ids=["a"])  # filtered set is ranked exactly
    assert [h.chunk_index for h in small] == [i for i in order if i < 50][:3]
