"""Compare retrieval strategies and reranking using labeled C function locations."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path

from embedpilot.adapters.c_parser import FunctionSlice
from embedpilot.code_search import (
    HYBRID_CANDIDATES,
    RERANK_CANDIDATES,
    CodeHit,
    CodeVectorIndex,
    candidate_trace,
    fuse_code_rankings,
    rerank_code_hits,
    search_functions,
)
from embedpilot.config import Budget
from embedpilot.corpus import read_snapshot
from embedpilot.errors import RagError
from embedpilot.query import validate_question
from embedpilot.tracing import Tracer


@dataclass(frozen=True)
class FunctionLabel:
    path: str
    name: str
    start_line: int


def _label(function: FunctionSlice) -> FunctionLabel:
    return FunctionLabel(function.path, function.name, function.start_line)


def _read_cases(path: Path, functions: list[FunctionSlice], budget: Budget):
    try:
        raw = read_snapshot(path, 1_048_576)
        data = json.loads(raw)
        version = data["version"]
        cases = data["cases"]
        if not isinstance(version, str) or not version.strip():
            raise ValueError
        if not isinstance(cases, list) or not 1 <= len(cases) <= 128:
            raise ValueError

        known = {_label(function) for function in functions}
        seen = set()
        validated = []
        for case in cases:
            case_id, query, expected = case["id"], case["query"], case["expected"]
            if not isinstance(case_id, str) or not case_id.strip() or case_id in seen:
                raise ValueError
            if not isinstance(query, str) or not isinstance(expected, list) or not expected:
                raise ValueError
            validate_question(query, budget.settings)
            labels = []
            for value in expected:
                label = FunctionLabel(**value)
                if type(label.start_line) is not int or label not in known:
                    raise RagError("unknown_code_eval_label", 2)
                labels.append(label)
            seen.add(case_id)
            validated.append((case_id, query, tuple(labels)))
    except (OSError, ValueError, TypeError, KeyError):
        raise RagError("invalid_code_eval_dataset", 2) from None
    return version, sha256(raw).hexdigest(), validated


def _score(hits: tuple[CodeHit, ...], expected: tuple[FunctionLabel, ...]) -> dict:
    return {
        "hit": any(_label(hit.function) in expected for hit in hits),
        "results": [
            {**asdict(_label(hit.function)), "end_line": hit.function.end_line, "score": hit.score}
            for hit in hits
        ],
    }


def evaluate_code(
    dataset: Path, functions: list[FunctionSlice], k: int, budget: Budget, tracer: Tracer
) -> dict:
    retrieval = {"mode": "compare", "k": k, "cases": []}
    with tracer.span("evaluate_c_retrieval", retrieval=retrieval):
        version, digest, cases = _read_cases(dataset, functions, budget)
        index = CodeVectorIndex(functions, budget, tracer)
        rerank_depth = max(k, RERANK_CANDIDATES)
        depth = max(rerank_depth, HYBRID_CANDIDATES)
        queries = []
        for case_id, query, expected in cases:
            keywords = search_functions(query, functions, depth, budget, tracer)
            vectors = index.search(query, depth, budget, tracer)
            hybrid = fuse_code_rankings(keywords, vectors, rerank_depth)
            reranked = rerank_code_hits(query, hybrid, k, budget, tracer)
            retrieval["cases"].append({
                mode: candidate_trace(hits) for mode, hits in (
                    ("keyword", keywords[:k]), ("vector", vectors[:k]),
                    ("hybrid", hybrid[:k]), ("rerank", reranked),
                )
            })
            queries.append({
                "query_id": case_id,
                "query": query,
                "expected": [asdict(label) for label in expected],
                "keyword": _score(keywords[:k], expected),
                "vector": _score(vectors[:k], expected),
                "hybrid": _score(hybrid[:k], expected),
                "rerank": _score(reranked, expected),
            })

        counts = {
            mode: sum(row[mode]["hit"] for row in queries)
            for mode in ("keyword", "vector", "hybrid", "rerank")
        }
        return {
            "dataset_version": version,
            "dataset_sha256": digest,
            "k": k,
            "case_count": len(queries),
            "function_count": len(functions),
            "keyword_hits": counts["keyword"],
            "vector_hits": counts["vector"],
            "hybrid_hits": counts["hybrid"],
            "rerank_hits": counts["rerank"],
            "keyword_hit_rate": counts["keyword"] / len(queries),
            "vector_hit_rate": counts["vector"] / len(queries),
            "hybrid_hit_rate": counts["hybrid"] / len(queries),
            "rerank_hit_rate": counts["rerank"] / len(queries),
            "queries": queries,
            "trace_id": tracer.trace_id,
        }
