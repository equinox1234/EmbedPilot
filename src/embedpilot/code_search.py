"""Offline keyword, vector and hybrid retrieval over C function definitions."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import re

from embedpilot.adapters.c_parser import FunctionSlice
from embedpilot.adapters.offline_models import FakeEmbedding
from embedpilot.adapters.vector_store import build_cosine_index, cosine_neighbors
from embedpilot.config import Budget
from embedpilot.errors import RagError
from embedpilot.ports import Vector
from embedpilot.tracing import Tracer


HYBRID_CANDIDATES = 10
RERANK_CANDIDATES = 3
_RRF_OFFSET = 60
_QUERY_STOPWORDS = frozenset({
    "a", "an", "the", "what", "which", "where", "when", "why", "how", "is", "are",
    "to", "of", "in", "by", "and", "or", "for", "from", "does", "do",
})
_IDENTIFIER = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")


_ALIASES = {
    "默认": "default",
    "波特率": "baud rate",
    "串口": "serial",
}
_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


@dataclass(frozen=True)
class CodeHit:
    function: FunctionSlice
    score: int | float
    matched_terms: tuple[str, ...] = ()


def candidate_trace(hits: tuple[CodeHit, ...]) -> list[dict]:
    """Identify candidates without logging their source, path or symbol names."""
    return [
        {
            "rank": rank,
            "id": sha256(f"{hit.function.path}\0{hit.function.start_byte}".encode()).hexdigest(),
            "score": hit.score,
        }
        for rank, hit in enumerate(hits, start=1)
    ]


def _terms(text: str) -> set[str]:
    return {word.casefold() for word in _WORD.findall(_CAMEL_BOUNDARY.sub(" ", text))}


def _expand_aliases(query: str) -> str:
    for source, replacement in _ALIASES.items():
        query = query.replace(source, f" {replacement} ")
    return query


def _rank_hits(hits: list[CodeHit], k: int) -> tuple[CodeHit, ...]:
    hits.sort(key=lambda hit: (-hit.score, hit.function.path, hit.function.start_byte))
    return tuple(hits[:k])


def search_functions(
    query: str, functions: list[FunctionSlice], k: int, budget: Budget, tracer: Tracer
) -> tuple[CodeHit, ...]:
    terms = _terms(_expand_aliases(query))

    with tracer.span("retrieve_c_keywords"):
        hits = []
        for function in functions:
            budget.remaining()
            name_matches = terms & _terms(function.name)
            source_matches = (terms & _terms(function.text)) - name_matches
            if name_matches or source_matches:
                hits.append(CodeHit(
                    function,
                    3 * len(name_matches) + len(source_matches),
                    tuple(sorted(name_matches | source_matches)),
                ))
        return _rank_hits(hits, k)


class CodeVectorIndex:
    def __init__(
        self, functions: list[FunctionSlice], budget: Budget, tracer: Tracer,
        *, saved_vectors: tuple[Vector, ...] | None = None,
    ) -> None:
        self._functions = tuple(functions)
        self._model = FakeEmbedding()
        self._index = None
        self.vectors: tuple[Vector, ...] = ()
        if saved_vectors is not None:
            if len(saved_vectors) != len(functions):
                raise RagError("invalid_code_index", 3)
            self.vectors = saved_vectors
            if saved_vectors:
                self._index = build_cosine_index(saved_vectors, self._model.profile.dimension)
            return
        if not functions:
            return

        vectors: list[Vector] = []
        size = budget.settings.embedding_batch
        with tracer.span("index_c_vectors"):
            for offset in range(0, len(functions), size):
                batch = functions[offset:offset + size]
                with tracer.span("embed_c_functions"):
                    produced = self._model.embed_documents(
                        tuple(_CAMEL_BOUNDARY.sub(" ", function.text) for function in batch),
                        timeout=budget.document_batch_timeout(),
                    )
                    budget.remaining()
                    if len(produced) != len(batch):
                        raise RagError("embedding_batch_mismatch", 3)
                    vectors.extend(produced)

            self.vectors = tuple(vectors)
            self._index = build_cosine_index(self.vectors, self._model.profile.dimension)

    def search(self, query: str, k: int, budget: Budget, tracer: Tracer) -> tuple[CodeHit, ...]:
        if self._index is None:
            return ()

        with tracer.span("retrieve_c_vectors"):
            with tracer.span("embed_c_query"):
                query_vector = self._model.embed_query(
                    _CAMEL_BOUNDARY.sub(" ", _expand_aliases(query)), timeout=budget.call_timeout()
                )
            budget.remaining()
            hits = [
                CodeHit(self._functions[position], score)
                for position, score in cosine_neighbors(self._index, query_vector)
                if score > 0
            ]
            return _rank_hits(hits, k)


def search_function_vectors(
    query: str, functions: list[FunctionSlice], k: int, budget: Budget, tracer: Tracer,
    *, vector_index: CodeVectorIndex | None = None,
) -> tuple[CodeHit, ...]:
    index = vector_index if vector_index is not None else CodeVectorIndex(functions, budget, tracer)
    return index.search(query, k, budget, tracer)


def fuse_code_rankings(
    keyword_hits: tuple[CodeHit, ...], vector_hits: tuple[CodeHit, ...], k: int
) -> tuple[CodeHit, ...]:
    scores: dict[tuple[str, int], float] = defaultdict(float)
    candidates = {}
    for ranking in (keyword_hits, vector_hits):
        for rank, hit in enumerate(ranking, start=1):
            key = hit.function.path, hit.function.start_byte
            candidates.setdefault(key, hit)
            scores[key] += 1 / (_RRF_OFFSET + rank)

    fused = [
        CodeHit(hit.function, scores[key], hit.matched_terms)
        for key, hit in candidates.items()
    ]
    return _rank_hits(fused, k)


def search_function_hybrid(
    query: str, functions: list[FunctionSlice], k: int, budget: Budget, tracer: Tracer,
    *, vector_index: CodeVectorIndex | None = None,
) -> tuple[CodeHit, ...]:
    depth = max(k, HYBRID_CANDIDATES)
    with tracer.span("retrieve_c_hybrid"):
        keywords = search_functions(query, functions, depth, budget, tracer)
        vectors = search_function_vectors(
            query, functions, depth, budget, tracer, vector_index=vector_index
        )
        return fuse_code_rankings(keywords, vectors, k)


def rerank_code_hits(
    query: str, candidates: tuple[CodeHit, ...], k: int, budget: Budget, tracer: Tracer
) -> tuple[CodeHit, ...]:
    terms = _terms(_expand_aliases(query)) - _QUERY_STOPWORDS
    exact_identifiers = {token.casefold() for token in _IDENTIFIER.findall(query)}
    with tracer.span("rerank_c_candidates"):
        overlaps = []
        for hit in candidates:
            budget.remaining()
            overlaps.append(terms & _terms(hit.function.text))

        frequencies = Counter(term for overlap in overlaps for term in overlap)
        weights = {
            term: len(candidates) + 1 - frequency
            for term, frequency in frequencies.items()
        }
        exact_bonus = sum(weights.values()) + 1
        rescored = []
        for hit, overlap in zip(candidates, overlaps, strict=True):
            score = sum(weights[term] for term in overlap)
            if hit.function.name.casefold() in exact_identifiers:
                score += exact_bonus
            rescored.append(CodeHit(hit.function, score, tuple(sorted(overlap))))

        # Python's stable sort preserves the incoming retrieval order on ties.
        rescored.sort(key=lambda hit: -hit.score)
        return tuple(rescored[:k])


def search_function_reranked(
    query: str, functions: list[FunctionSlice], k: int, budget: Budget, tracer: Tracer,
    *, vector_index: CodeVectorIndex | None = None,
) -> tuple[CodeHit, ...]:
    candidates = search_function_hybrid(
        query, functions, max(k, RERANK_CANDIDATES), budget, tracer, vector_index=vector_index
    )
    return rerank_code_hits(query, candidates, k, budget, tracer)
