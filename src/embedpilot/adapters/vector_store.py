"""In-process exact cosine indexing for bounded local corpora."""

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


def build_cosine_index(vectors: tuple[Vector, ...], dimension: int) -> faiss.IndexFlatIP:
    matrix = np.asarray([_unit_vector(vector, dimension) for vector in vectors], dtype=np.float32)
    index = faiss.IndexFlatIP(dimension)
    index.add(matrix)
    return index


def cosine_neighbors(index: faiss.IndexFlatIP, query: Vector) -> list[tuple[int, float]]:
    # Return the whole bounded index so callers can resolve ties before Top-K.
    normalized = np.asarray([_unit_vector(query, index.d)], dtype=np.float32)
    scores, positions = index.search(normalized, index.ntotal)
    return [(int(position), float(score)) for score, position in zip(scores[0], positions[0], strict=True)]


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
        index = build_cosine_index(vectors, profile.dimension)
        return IndexSnapshot(corpus_digest, profile, chunking_profile, chunks, index)

    def search(
        self, snapshot: IndexSnapshot, vector: Vector, profile: EmbeddingProfile, k: int
    ) -> tuple[Hit, ...]:
        if k < 1:
            raise RagError("invalid_top_k", 2)
        if snapshot.profile != profile:
            raise RagError("embedding_profile_mismatch", 3)
        hits = [
            Hit(snapshot.chunks[position], score)
            for position, score in cosine_neighbors(snapshot._index, vector)
        ]
        hits.sort(key=lambda hit: (-hit.score, hit.chunk.chunk_id))
        return tuple(hits[:k])
