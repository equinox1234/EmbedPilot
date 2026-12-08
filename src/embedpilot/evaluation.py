"""Run reproducible retrieval evaluation without invoking generation."""

from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import platform
from time import monotonic
import tracemalloc

from embedpilot.adapters.vector_store import FaissVectorStore, IndexSnapshot
from embedpilot.config import Budget
from embedpilot.corpus import read_snapshot
from embedpilot.errors import RagError
from embedpilot.ports import EmbeddingProvider
from embedpilot.query import retrieve
from embedpilot.tracing import Tracer


def _read_dataset(path: Path, snapshot: IndexSnapshot) -> tuple[str, list[tuple[str, str, set[str]]]]:
    try:
        raw = read_snapshot(path, 1_048_576)
        data = json.loads(raw)
        if data["corpus_digest"] != snapshot.corpus_digest:
            raise RagError("dataset_corpus_mismatch", 2)
        if data["chunking_profile"] != list(snapshot.chunking_profile):
            raise RagError("dataset_chunking_mismatch", 2)
        version = data["version"]
        queries = data["queries"]
        if not isinstance(version, str) or not version or not 1 <= len(queries) <= 128:
            raise ValueError

        allowed = {chunk.chunk_id for chunk in snapshot.chunks}
        seen = set()
        validated = []
        for query in queries:
            name, text, labels = query["id"], query["text"], query["relevant_chunk_ids"]
            if (
                not isinstance(name, str)
                or not name
                or name in seen
                or not isinstance(text, str)
                or not isinstance(labels, list)
                or not labels
                or not set(labels) <= allowed
            ):
                raise ValueError
            seen.add(name)
            validated.append((name, text, set(labels)))
        return version, validated
    except (ValueError, OSError, TypeError, KeyError):
        raise RagError("invalid_dataset", 2) from None


def _code_digest() -> str:
    package = Path(__file__).parent
    digest = sha256()
    for path in sorted(package.rglob("*.py")):
        digest.update(path.relative_to(package).as_posix().encode())
        digest.update(b"\0")
        digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def evaluate(
    dataset: Path,
    snapshot: IndexSnapshot,
    provider: EmbeddingProvider,
    store: FaissVectorStore,
    k: int,
    budget: Budget,
    tracer: Tracer,
) -> dict:
    with tracer.span("evaluate"):
        version, queries = _read_dataset(dataset, snapshot)
        started = monotonic()
        results = []
        for name, question, relevant in queries:
            hits = retrieve(question, snapshot, provider, store, k, budget, tracer)
            retrieved = {hit.chunk.chunk_id for hit in hits}
            results.append(
                {
                    "query_id": name,
                    "relevant_chunk_ids": sorted(relevant),
                    "hits": [{"chunk_id": hit.chunk.chunk_id, "score": hit.score} for hit in hits],
                    "recall_at_k": len(retrieved & relevant) / len(relevant),
                }
            )

        elapsed = max(monotonic() - started, 1e-9)
        return {
            "dataset_version": version,
            "corpus_digest": snapshot.corpus_digest,
            "code_sha256": _code_digest(),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "embedding_profile": asdict(snapshot.profile),
            "chunking_profile": list(snapshot.chunking_profile),
            "chunk_count": len(snapshot.chunks),
            "k": k,
            "queries": results,
            "recall_at_k": sum(result["recall_at_k"] for result in results) / len(results),
            "retrieval_elapsed_ms": round(elapsed * 1000, 3),
            "queries_per_second": round(len(results) / elapsed, 3),
            "python_peak_traced_bytes": tracemalloc.get_traced_memory()[1],
            "index_vector_bytes": len(snapshot.chunks) * snapshot.profile.dimension * 4,
            "trace_id": tracer.trace_id,
        }
