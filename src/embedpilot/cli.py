"""Offline document RAG command-line interface."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import tracemalloc

from embedpilot.adapters.offline_models import FakeEmbedding, FakeLLM
from embedpilot.adapters.vector_store import FaissVectorStore
from embedpilot.config import Budget, Settings
from embedpilot.errors import DocumentParseError, RagError
from embedpilot.evaluation import evaluate
from embedpilot.ingestion import ingest
from embedpilot.query import answer_question, validate_question
from embedpilot.tracing import Tracer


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


def main(argv: list[str] | None = None) -> int:
    tracer = Tracer(sys.stderr)
    settings = Settings()
    budget = Budget(settings)
    started_tracing = False
    try:
        with tracer.span("command"):
            args = _parser().parse_args(argv)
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
