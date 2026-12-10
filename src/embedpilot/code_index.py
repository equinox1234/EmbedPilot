"""Persist bounded code embeddings as JSON; construct the FAISS index locally."""

from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path

from embedpilot.adapters.c_parser import FunctionSlice
from embedpilot.adapters.offline_models import FakeEmbedding
from embedpilot.code_search import CodeVectorIndex
from embedpilot.config import Budget
from embedpilot.corpus import read_snapshot
from embedpilot.errors import RagError
from embedpilot.tracing import Tracer


_FORMAT = "embedpilot-code-embeddings-v1"
_MAX_BYTES = 4 * 1024 * 1024


def _digest(functions: list[FunctionSlice]) -> str:
    digest = sha256()
    for function in functions:
        digest.update(json.dumps(asdict(function), sort_keys=True).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def save_code_index(
    output: Path, corpus: Path, functions: list[FunctionSlice], budget: Budget, tracer: Tracer
) -> dict:
    with tracer.span("save_c_index"):
        try:
            if output.resolve().is_relative_to(corpus.resolve()):
                raise RagError("index_inside_corpus", 2)
            index = CodeVectorIndex(functions, budget, tracer)
            data = {
                "format": _FORMAT,
                "profile": asdict(FakeEmbedding.profile),
                "function_digest": _digest(functions),
                "vectors": index.vectors,
            }
            raw = json.dumps(data, separators=(",", ":"), allow_nan=False).encode("ascii")
            if len(raw) > _MAX_BYTES:
                raise RagError("code_index_byte_limit", 3)
            budget.remaining()
            # Refuse existing targets. Readers validate the complete JSON before use.
            with output.open("xb") as file:
                try:
                    file.write(raw)
                    file.flush()
                    os.fsync(file.fileno())
                except OSError:
                    file.close()
                    output.unlink(missing_ok=True)
                    raise
        except FileExistsError:
            raise RagError("code_index_exists", 2) from None
        except OSError:
            raise RagError("code_index_write_error", 2) from None
        return {"function_count": len(functions), "index_bytes": len(raw), "trace_id": tracer.trace_id}


def load_code_index(
    path: Path, functions: list[FunctionSlice], budget: Budget, tracer: Tracer
) -> CodeVectorIndex:
    with tracer.span("load_c_index"):
        try:
            data = json.loads(read_snapshot(path, _MAX_BYTES))
            if data["format"] != _FORMAT or data["profile"] != asdict(FakeEmbedding.profile):
                raise RagError("code_index_profile_mismatch", 3)
            if data["function_digest"] != _digest(functions):
                raise RagError("stale_code_index", 3)
            rows = data["vectors"]
            if not isinstance(rows, list) or len(rows) != len(functions):
                raise ValueError
            dimension = FakeEmbedding.profile.dimension
            if any(
                not isinstance(row, list) or len(row) != dimension
                or any(type(value) not in (int, float) for value in row)
                for row in rows
            ):
                raise ValueError
            vectors = tuple(tuple(float(value) for value in row) for row in rows)
            budget.remaining()
            return CodeVectorIndex(functions, budget, tracer, saved_vectors=vectors)
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            raise RagError("invalid_code_index", 3) from None
