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
    repair_review = commands.add_parser("repair-review", help="Assess fixed repair test results")
    repair_review.add_argument("--evidence", type=Path, required=True)
    repair_review.add_argument("--patch", type=Path, help="Verify the candidate against the tested patch digest")
    repair_approve = commands.add_parser("repair-approve", help="Record human approval of a tested patch")
    repair_approve.add_argument("--evidence", type=Path, required=True)
    repair_approve.add_argument("--patch", type=Path, required=True)
    repair_approve.add_argument("--confirm-sha256", required=True, help="Digest from the reviewed result")
    repair_premerge = commands.add_parser("repair-premerge", help="Check approved repair inputs before merging")
    repair_premerge.add_argument("--evidence", type=Path, required=True)
    repair_premerge.add_argument("--patch", type=Path, required=True)
    repair_premerge.add_argument("--approval", type=Path, required=True)
    repair_premerge.add_argument("--signature", type=Path)
    repair_premerge.add_argument("--allowed-signers", type=Path)
    repair_premerge.add_argument("--principal")
    repair_verify = commands.add_parser("repair-verify", help="Run the fixed repair sample in isolated Linux")
    repair_verify.add_argument("--toolchain", type=Path, required=True)
    repair_verify.add_argument("--evidence-out", type=Path, required=True)
    repair_verify.add_argument("--candidate", choices=("fixed", "regression"), default="fixed")
    repair_run = commands.add_parser("repair-run", help="Generate and verify a repair for a pinned C task")
    repair_run.add_argument("--task", required=True, type=Path)
    repair_run.add_argument("--repo", required=True, type=Path)
    repair_run.add_argument("--toolchain", required=True, type=Path)
    repair_run.add_argument("--output", required=True, type=Path)
    repair_run.add_argument("--attempts", type=int, default=2, choices=range(1, 5))
    repair_eval = commands.add_parser("repair-eval", help="Compare one attempt with bounded repair feedback")
    repair_eval.add_argument("--task", type=Path, action="append", required=True)
    repair_eval.add_argument("--repo", type=Path, required=True)
    repair_eval.add_argument("--toolchain", type=Path, required=True)
    repair_eval.add_argument("--output", type=Path, required=True)
    repair_import = commands.add_parser("repair-import", help="Inspect metadata from a SWE-bench JSONL export")
    repair_import.add_argument("--dataset", type=Path, required=True)
    repair_public = commands.add_parser("repair-public", help="Verify the pinned libmodbus timeout case")
    repair_public.add_argument("--source", type=Path, required=True)
    repair_public.add_argument("--toolchain", type=Path, required=True)
    repair_public.add_argument("--output", type=Path, required=True)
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
    agent = commands.add_parser("agent", help="Find local evidence with a read-only agent")
    agent.add_argument("--question", required=True, action="append", help="Repeat for a follow-up")
    online = agent.add_mutually_exclusive_group()
    online.add_argument("--openai-model", help="Send one public question to OpenAI for routing")
    online.add_argument("--maas", action="store_true", help="Route one public question using the configured DeepSeek endpoint")
    agent_eval = commands.add_parser("agent-eval", help="Evaluate offline tool selection and arguments")
    agent_eval.add_argument("--dataset", type=Path, required=True)
    for command in (agent, agent_eval):
        command.add_argument("--log", type=Path, help="Authorized local UTF-8 log")
        command.add_argument("--docs", type=Path, help="Authorized document directory")
        command.add_argument("--runtime", choices=("handwritten", "langgraph"), default="handwritten")
        command.add_argument("--corpus", type=Path, help="Authorized directory of C files")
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
            if args.command == "repair-review":
                from embedpilot.repair_review import review_repair

                with tracer.span("repair_review"):
                    result = {**review_repair(args.evidence, args.patch), "trace_id": tracer.trace_id}
            elif args.command == "repair-approve":
                from embedpilot.repair_review import approve_repair

                with tracer.span("repair_approve"):
                    approval = approve_repair(args.evidence, args.patch, args.confirm_sha256)
                    result = {**approval, "trace_id": tracer.trace_id}
            elif args.command == "repair-premerge":
                from embedpilot.repair_review import check_premerge
                from embedpilot.repair_signature import ApprovalSignature

                with tracer.span("repair_premerge"):
                    fields = (args.signature, args.allowed_signers, args.principal)
                    if any(value is not None for value in fields) and None in fields:
                        raise RagError("repair_signature_arguments_required", 2)
                    signature = ApprovalSignature(*fields) if args.signature is not None else None
                    decision = check_premerge(args.evidence, args.patch, args.approval, signature)
                    result = {**decision, "trace_id": tracer.trace_id}
            elif args.command == "repair-verify":
                from embedpilot.repair_verify import verify_repair

                with tracer.span("repair_verify"):
                    review = verify_repair(args.toolchain, args.evidence_out, args.candidate)
                    result = {**review, "trace_id": tracer.trace_id}
            elif args.command == "repair-run":
                from embedpilot.repair_task import run_repair

                result = run_repair(args.task, args.repo, args.toolchain, args.output, args.attempts, tracer)
            elif args.command == "repair-eval":
                from embedpilot.repair_evaluation import evaluate_repairs

                result = evaluate_repairs(args.task, args.repo, args.toolchain, args.output, tracer)
            elif args.command == "repair-import":
                from embedpilot.repair_evaluation import import_swebench

                with tracer.span("repair_import"):
                    result = {"cases": import_swebench(args.dataset), "trace_id": tracer.trace_id}
            elif args.command == "repair-public":
                from embedpilot.repair_public import run_public_case

                with tracer.span("repair_public"):
                    result = {**run_public_case(args.source, args.toolchain, args.output), "trace_id": tracer.trace_id}
            elif args.command == "symbols":
                functions = _scan_c_functions(args.corpus, budget, tracer)
                result = {"functions": [asdict(function) for function in functions], "trace_id": tracer.trace_id}
            elif args.command in {"agent", "agent-eval"}:
                from embedpilot.agent import TaskMemory, run_agent
                from embedpilot.agent_evaluation import evaluate_agent
                from embedpilot.agent_tools import ToolRegistry, ToolSpec
                from embedpilot.tool_worker import run_local_worker
                from embedpilot.code_search import CodeVectorIndex, search_function_reranked

                # Resolve the C function list only if the read-only tool is selected.
                functions = None
                vector_index = None

                def search_code(question: str, _timeout: float) -> list[dict]:
                    nonlocal functions, vector_index
                    if args.corpus is None:
                        raise RagError("agent_corpus_required", 2)
                    if functions is None:
                        functions = _scan_c_functions(args.corpus, budget, tracer)
                        vector_index = CodeVectorIndex(functions, budget, tracer)
                    return [
                        {
                            "kind": "code", "name": hit.function.name, "path": hit.function.path,
                            "start_line": hit.function.start_line, "end_line": hit.function.end_line,
                            "excerpt": hit.function.text[:640],
                            "excerpt_truncated": len(hit.function.text) > 640,
                        }
                        for hit in search_function_reranked(
                            question, functions, 1, budget, tracer, vector_index=vector_index
                        )
                    ]

                def log_tool(_question: str, timeout: float) -> list[dict]:
                    if args.log is None:
                        raise RagError("agent_log_required", 2)
                    with tracer.span("isolated_log_tool"):
                        return run_local_worker(
                            (sys.executable, "-I", "-m", "embedpilot.log_worker"),
                            {"path": str(args.log)},
                            timeout,
                        )

                document_snapshot = None
                document_model = FakeEmbedding()
                document_store = FaissVectorStore()

                def document_tool(question: str, _timeout: float) -> list[dict]:
                    nonlocal document_snapshot
                    if args.docs is None:
                        raise RagError("agent_documents_required", 2)
                    if document_snapshot is None:
                        document_snapshot = ingest(args.docs, document_model, document_store, budget, tracer)
                    result = answer_question(
                        question, document_snapshot, document_model, FakeLLM(), document_store,
                        settings.top_k, budget, tracer,
                    )
                    return [
                        {
                            "kind": "document", "answer": result.answer, "path": cite.source.source_path,
                            "page": cite.source.page, "excerpt": cite.excerpt[:640],
                            "excerpt_truncated": len(cite.excerpt) > 640,
                        }
                        for cite in result.citations
                    ]

                tools = ToolRegistry()
                tools.register("code-search", ToolSpec(search_code))
                tools.register("log-inspect", ToolSpec(log_tool))
                tools.register("document-ask", ToolSpec(document_tool))
                if args.command == "agent-eval":
                    result = evaluate_agent(args.dataset, tools, budget, tracer, runtime=args.runtime)
                else:
                    if len(args.question) > 8:
                        raise RagError("agent_turn_budget", 2)
                    planner = None
                    if args.openai_model is not None or args.maas:
                        from embedpilot.adapters.openai_planner import MaaSPlanner, OpenAIPlanner

                        if len(args.question) != 1:
                            raise RagError("online_agent_single_question", 2)
                        available = {
                            name for name, source in (
                                ("code-search", args.corpus), ("log-inspect", args.log),
                                ("document-ask", args.docs),
                            ) if source is not None
                        }
                        planner = (
                            MaaSPlanner("deepseek-v4.1-flash-1017", available, budget) if args.maas
                            else OpenAIPlanner(args.openai_model, available, budget)
                        )
                    memory = TaskMemory()
                    turns = []
                    for question in args.question:
                        validate_question(question, settings)
                        turns.append(run_agent(question, tools, budget, tracer, memory, planner, runtime=args.runtime))
                    result = turns[-1] if len(turns) == 1 else {"turns": turns, "trace_id": tracer.trace_id}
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
