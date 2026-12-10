"""Offline document RAG command-line interface."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import tracemalloc
from typing import TYPE_CHECKING

from embedpilot.adapters.offline_models import FakeEmbedding, FakeLLM
from embedpilot.adapters.vector_store import FaissVectorStore
from embedpilot.config import Budget, Settings
from embedpilot.corpus import read_corpus
from embedpilot.errors import DocumentParseError, RagError
from embedpilot.evaluation import evaluate
from embedpilot.ingestion import ingest
from embedpilot.query import answer_question, validate_question
from embedpilot.tracing import Tracer

if TYPE_CHECKING:
    from embedpilot.adapters.c_parser import FunctionSlice


class CommandParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise RagError("invalid_arguments", 2)


def _parser() -> argparse.ArgumentParser:
    parser = CommandParser(prog="embedpilot", description="Offline document RAG")
    commands = parser.add_subparsers(dest="command", required=True)
    ask = commands.add_parser("ask", help="Answer from a local corpus")
    ask.add_argument("--question", required=True)
    evaluation = commands.add_parser("eval", help="Measure recall on a fixed local dataset")
    evaluation.add_argument("--dataset", required=True, type=Path)
    for command in (ask, evaluation):
        command.add_argument("--corpus", required=True, type=Path, help="Authorized read-only corpus")
        command.add_argument("--top-k", type=int)
    symbols = commands.add_parser("symbols", help="List C function definitions with source locations")
    code_search = commands.add_parser("code-search", help="Find related C functions")
    code_search.add_argument("--query", required=True)
    code_search.add_argument("--index", type=Path, help="Reuse saved vectors in vector-based modes")
    code_search.add_argument("--top-k", type=int)
    code_search.add_argument("--mode", choices=("keyword", "vector", "hybrid", "rerank"), default="keyword")
    code_eval = commands.add_parser("code-eval", help="Compare C retrieval modes and reranking")
    code_eval.add_argument("--dataset", required=True, type=Path)
    code_eval.add_argument("--top-k", type=int, default=1)
    code_calls = commands.add_parser("code-calls", help="List C call sites and potential targets")
    code_calls.add_argument("--function", help="Show calls from this function only")
    code_index = commands.add_parser("code-index", help="Save C function embeddings")
    code_index.add_argument("--output", required=True, type=Path)
    for command in (symbols, code_search, code_eval, code_calls, code_index):
        command.add_argument("--corpus", required=True, type=Path, help="Authorized directory of C files")
    return parser


def _error(code: str, exit_code: int, tracer: Tracer) -> int:
    messages = {
        1: "Internal failure.",
        2: "Check the command arguments, corpus access or evaluation data.",
        3: "Could not build or use the local corpus index.",
        4: "A model response or operation deadline could not be satisfied.",
    }
    print(json.dumps({
        "error_code": code,
        "message": messages[exit_code],
        "trace_id": tracer.trace_id,
    }), file=sys.stderr)
    return exit_code


def _scan_c_functions(corpus: Path, budget: Budget, tracer: Tracer) -> list["FunctionSlice"]:
    from embedpilot.adapters.c_parser import CFunctionParser, C_SUFFIXES, MAX_C_SOURCE_BYTES

    parser = CFunctionParser()
    functions = []
    with tracer.span("scan_c_symbols"):
        for source in read_corpus(
            corpus, budget.settings, budget, MAX_C_SOURCE_BYTES, suffixes=C_SUFFIXES
        ):
            with tracer.span("parse_c"):
                functions.extend(parser.extract(source))
                if len(functions) > budget.settings.max_chunks:
                    raise RagError("c_function_budget", 3)
    return functions


def main(argv: list[str] | None = None) -> int:
    tracer = Tracer(sys.stderr)
    settings = Settings()
    budget = Budget(settings)
    started_tracing = False
    try:
        with tracer.span("command"):
            args = _parser().parse_args(argv)
            if args.command == "symbols":
                functions = _scan_c_functions(args.corpus, budget, tracer)
                result = {"functions": [asdict(function) for function in functions], "trace_id": tracer.trace_id}
            elif args.command == "code-calls":
                from embedpilot.code_calls import find_code_calls

                relations = find_code_calls(args.corpus, args.function, budget, tracer)
                result = {"calls": [asdict(relation) for relation in relations], "trace_id": tracer.trace_id}
            elif args.command == "code-index":
                from embedpilot.code_index import save_code_index

                functions = _scan_c_functions(args.corpus, budget, tracer)
                result = save_code_index(args.output, args.corpus, functions, budget, tracer)
            elif args.command == "code-search":
                from embedpilot.code_search import (
                    candidate_trace,
                    search_function_hybrid,
                    search_function_reranked,
                    search_function_vectors,
                    search_functions,
                )

                k = settings.top_k if args.top_k is None else args.top_k
                settings.check_top_k(k)
                validate_question(args.query, settings)
                functions = _scan_c_functions(args.corpus, budget, tracer)
                searches = {
                    "keyword": search_functions,
                    "vector": search_function_vectors,
                    "hybrid": search_function_hybrid,
                    "rerank": search_function_reranked,
                }
                retrieval = {"mode": args.mode, "k": k}
                with tracer.span("code_search", retrieval=retrieval):
                    if args.index is not None:
                        from embedpilot.code_index import load_code_index

                        if args.mode == "keyword":
                            raise RagError("code_index_requires_vector_mode", 2)
                        index = load_code_index(args.index, functions, budget, tracer)
                        hits = searches[args.mode](args.query, functions, k, budget, tracer, vector_index=index)
                    else:
                        hits = searches[args.mode](args.query, functions, k, budget, tracer)
                    retrieval["candidates"] = candidate_trace(hits)
                result = {"mode": args.mode, "hits": [asdict(hit) for hit in hits], "trace_id": tracer.trace_id}
            elif args.command == "code-eval":
                from embedpilot.code_evaluation import evaluate_code

                settings.check_top_k(args.top_k)
                functions = _scan_c_functions(args.corpus, budget, tracer)
                result = evaluate_code(args.dataset, functions, args.top_k, budget, tracer)
            else:
                k = settings.top_k if args.top_k is None else args.top_k
                settings.check_top_k(k)
                if args.command == "ask":
                    validate_question(args.question, settings)
                elif not tracemalloc.is_tracing():
                    tracemalloc.start()
                    started_tracing = True

                provider = FakeEmbedding()
                store = FaissVectorStore()
                snapshot = ingest(args.corpus, provider, store, budget, tracer)
                if args.command == "ask":
                    result = asdict(answer_question(
                        args.question, snapshot, provider, FakeLLM(), store, k, budget, tracer
                    ))
                else:
                    result = evaluate(args.dataset, snapshot, provider, store, k, budget, tracer)
            budget.remaining()
    except DocumentParseError as error:
        return _error(error.code, 3, tracer)
    except RagError as error:
        return _error(error.code, error.exit_code, tracer)
    except TimeoutError:
        return _error("adapter_timeout", 4, tracer)
    except Exception:
        return _error("internal_error", 1, tracer)
    finally:
        if started_tracing:
            tracemalloc.stop()

    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
