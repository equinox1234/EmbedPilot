from dataclasses import replace

import pytest

from embedpilot.adapters.vector_store import FaissVectorStore
from embedpilot.domain import Chunk, EmbeddingProfile, SourceRef
from embedpilot.errors import RagError


PROFILE = EmbeddingProfile("test", "xy", 2, "same", "same")


def make_chunk(key):
    return Chunk(key, "doc", key, SourceRef("a.md", "digest", "segment", None, 0, 1))


@pytest.mark.parametrize("order", [("B", "C", "A"), ("A", "C", "B")])
def test_ties_are_resolved_before_the_top_k_cutoff(order):
    values = {"A": (3.0, 4.0), "B": (3.0, -4.0), "C": (0.0, 2.0)}
    store = FaissVectorStore()
    snapshot = store.build(
        tuple(map(make_chunk, order)), tuple(values[key] for key in order), PROFILE,
        corpus_digest="test", chunking_profile=(8, 2),
    )
    hits = store.search(snapshot, (1.0, 0.0), PROFILE, 10)
    assert [hit.chunk.chunk_id for hit in hits] == ["A", "B", "C"]
    assert [hit.score for hit in hits] == pytest.approx([0.6, 0.6, 0.0])
    assert store.search(snapshot, (1.0, 0.0), PROFILE, 1)[0].chunk.chunk_id == "A"
    with pytest.raises(RagError, match="embedding_profile_mismatch"):
        store.search(snapshot, (1.0, 0.0), replace(PROFILE, model="other"), 1)


@pytest.mark.parametrize("vector", [(0.0, 0.0), (1.0,), (float("nan"), 1.0)])
def test_index_rejects_invalid_vectors(vector):
    with pytest.raises(RagError):
        FaissVectorStore().build(
            (make_chunk("A"),), (vector,), PROFILE, corpus_digest="test", chunking_profile=(8, 2),
        )
