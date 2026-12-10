"""Run labeled offline agent tool-selection cases."""

import json
from pathlib import Path

from embedpilot.agent import run_agent
from embedpilot.agent_tools import ToolRegistry
from embedpilot.config import Budget
from embedpilot.corpus import read_snapshot
from embedpilot.errors import RagError
from embedpilot.query import validate_question
from embedpilot.tracing import Tracer


def evaluate_agent(dataset: Path, tools: ToolRegistry, budget: Budget, tracer: Tracer, *, runtime: str = "handwritten") -> dict:
    try:
        data = json.loads(read_snapshot(dataset, 65_536))
        cases = data["cases"]
        if not isinstance(data["version"], str) or not isinstance(cases, list) or not 1 <= len(cases) <= 32:
            raise ValueError
        for case in cases:
            if not isinstance(case["id"], str) or not isinstance(case["question"], str):
                raise ValueError
            if not isinstance(case["expected_tools"], list) or not all(
                name in tools.names() for name in case["expected_tools"]
            ):
                raise ValueError
    except (OSError, KeyError, TypeError, ValueError):
        raise RagError("invalid_agent_dataset", 2) from None

    results = []
    for case in cases:
        question = case["question"]
        validate_question(question, budget.settings)
        actual = run_agent(question, tools, budget, tracer, runtime=runtime)
        expected = case["expected_tools"]
        correct_tools = actual["tool_calls"] == expected
        correct_arguments = [
            step["arguments"] for step in actual["plan"]
        ] == [{"query": question} for _ in expected]
        results.append({
            "id": case["id"], "tools": actual["tool_calls"],
            "tools_correct": correct_tools, "arguments_correct": correct_arguments,
            "passed": correct_tools and correct_arguments,
        })

    return {
        "dataset_version": data["version"], "cases": results, "count": len(results),
        "passed": sum(row["passed"] for row in results), "trace_id": tracer.trace_id,
    }
