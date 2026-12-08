"""An in-process exact cosine index for the bounded V0.1 corpus."""

from dataclasses import dataclass
from math import hypot, isfinite

import faiss
import numpy as np

from embedpilot.domain import Chunk, EmbeddingProfile, Hit
from embedpilot.errors import RagError
from embedpilot.ports import Vector


@dataclass(frozen=True)
class IndexSnapshot:
    corpus_digest: str
    profile: EmbeddingProfile
    chunking_profile: tuple[int, int]
    chunks: tuple[Chunk, ...]
    _index: faiss.IndexFlatIP
    schema_version: int = 1


def _unit_vector(vector: Vector, dimension: int) -> tuple[float, ...]:
    if dimension <= 0 or len(vector) != dimension or not all(map(isfinite, vector)):
        raise RagError("invalid_vector", 3)
    scale = max(map(abs, vector))
    if not scale:
        raise RagError("zero_vector", 3)
    scaled = tuple(value / scale for value in vector)
    norm = hypot(*scaled)
    return tuple(value / norm for value in scaled)


class FaissVectorStore:
    def build(
        self,
        chunks: tuple[Chunk, ...],
        vectors: tuple[Vector, ...],
        profile: EmbeddingProfile,
        *,
        corpus_digest: str,
        chunking_profile: tuple[int, int],
    ) -> IndexSnapshot:
        if not chunks or len(chunks) != len(vectors):
            raise RagError("invalid_index_contents", 3)
        if len({chunk.chunk_id for chunk in chunks}) != len(chunks):
            raise RagError("duplicate_chunk_id", 3)
        matrix = np.asarray([_unit_vector(v, profile.dimension) for v in vectors], dtype=np.float32)
        index = faiss.IndexFlatIP(profile.dimension)
        index.add(matrix)
        return IndexSnapshot(corpus_digest, profile, chunking_profile, chunks, index)

    def search(
        self, snapshot: IndexSnapshot, vector: Vector, profile: EmbeddingProfile, k: int
    ) -> tuple[Hit, ...]:
        if k < 1:
            raise RagError("invalid_top_k", 2)
        if snapshot.profile != profile:
            raise RagError("embedding_profile_mismatch", 3)
        normalized = np.asarray([_unit_vector(vector, profile.dimension)], dtype=np.float32)
        # Score the whole bounded index so ties at the cutoff can be ordered by ID.
        scores, indices = snapshot._index.search(normalized, len(snapshot.chunks))
        hits = [
            Hit(snapshot.chunks[int(index)], float(score))
            for score, index in zip(scores[0], indices[0], strict=True)
        ]
        hits.sort(key=lambda hit: (-hit.score, hit.chunk.chunk_id))
        return tuple(hits[:k])
