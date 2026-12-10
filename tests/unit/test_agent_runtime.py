from io import StringIO

import pytest

from embedpilot.agent import AgentState, Stage, run_agent
from embedpilot.agent_tools import ToolRegistry, ToolSpec
from embedpilot.config import Budget, Settings
from embedpilot.errors import RagError
from embedpilot.tracing import Tracer


def test_registry_rejects_unregistered_write_tools_and_bad_arguments():
    registry = ToolRegistry()
    registry.register("write", ToolSpec(lambda query, timeout: pytest.fail("write was invoked"), read_only=False))
    registry.register("read", ToolSpec(lambda query, timeout: pytest.fail("bad read was invoked")))
    budget, trace = Budget(Settings()), Tracer(StringIO())
    for name in ("unknown", "write"):
        with pytest.raises(RagError, match="agent_tool_denied"):
            registry.execute(name, {"query": "hello"}, budget, trace)
    with pytest.raises(RagError, match="agent_invalid_tool_arguments"):
        registry.execute("read", {"query": "", "path": "file"}, budget, trace)


def test_retry_is_limited_to_two_attempts():
    calls = []

    def timeout(query, _timeout):
        calls.append(query)
        raise TimeoutError

    registry = ToolRegistry()
    registry.register("read", ToolSpec(timeout))
    with pytest.raises(RagError, match="agent_tool_timeout"):
        registry.execute("read", {"query": "hello"}, Budget(Settings()), Tracer(StringIO()))
    assert calls == ["hello", "hello"]


def test_illegal_state_transition_is_rejected():
    with pytest.raises(RagError, match="invalid_agent_transition"):
        AgentState().advance(Stage.DONE)


def test_context_filters_tool_evidence_larger_than_budget():
    registry = ToolRegistry()
    registry.register("code-search", ToolSpec(lambda query, timeout: [
        {"kind": "code", "name": "oversize", "excerpt": "字" * 5000},
        {"kind": "code", "name": "small", "path": "demo.c", "start_line": 1, "end_line": 2},
    ]))
    result = run_agent("哪个函数？", registry, Budget(Settings()), Tracer(StringIO()))
    assert result["context_bytes"] <= 4096
    assert [item["name"] for item in result["citations"]] == ["small"]
