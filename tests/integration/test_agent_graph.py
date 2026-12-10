from io import StringIO
import json
from pathlib import Path
import socket

import pytest

from embedpilot.agent import run_agent
from embedpilot.agent_tools import ToolRegistry, ToolSpec
from embedpilot.cli import main
from embedpilot.config import Budget, Settings
from embedpilot.errors import RagError
from embedpilot.tracing import Tracer


pytest.importorskip("langgraph")
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.mark.parametrize(
    "argv",
    [
        [
            "agent-eval", "--corpus", str(FIXTURES / "code-rag"),
            "--docs", str(FIXTURES / "document-rag" / "markdown"),
            "--log", str(FIXTURES / "agent-demo.txt"),
            "--dataset", str(FIXTURES / "agent-evaluation.json"),
        ],
        [
            "agent", "--corpus", str(FIXTURES / "code-rag"),
            "--log", str(FIXTURES / "agent-demo.txt"),
            "--question", "查找写了 9600 的函数和故障日志",
            "--question", "刚才它在哪里？",
        ],
        ["agent", "--docs", str(FIXTURES / "document-rag" / "pdf"),
         "--question", "文档里记录的波特率是多少？"],
    ],
)
def test_langgraph_matches_the_handwritten_runtime(argv, capsys, monkeypatch):
    def network_denied(*args, **kwargs):
        pytest.fail("Offline runner attempted a network connection")

    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setattr(socket.socket, "connect", network_denied)

    results = []
    traces = []
    for runtime in ("handwritten", "langgraph"):
        assert main([*argv, "--runtime", runtime]) == 0
        streams = capsys.readouterr()
        result = json.loads(streams.out)
        result.pop("trace_id")
        for turn in result.get("turns", []):
            turn.pop("trace_id")
        results.append(result)
        traces.append([event["operation"] for event in map(json.loads, streams.err.splitlines())])

    assert results[0] == results[1]
    assert traces[0] == traces[1]
    if argv[0] == "agent-eval":
        assert results[1]["passed"] == results[1]["count"] == 6


def test_graph_and_handwritten_propagate_the_same_timeout():
    for runtime in ("handwritten", "langgraph"):
        calls = []

        def timeout(query, _timeout):
            calls.append(query)
            raise TimeoutError

        tools = ToolRegistry()
        tools.register("code-search", ToolSpec(timeout))
        with pytest.raises(RagError) as error:
            run_agent(
                "哪个函数？", tools, Budget(Settings()), Tracer(StringIO()), runtime=runtime
            )
        assert error.value.code == "agent_tool_timeout"
        assert error.value.exit_code == 4
        assert len(calls) == 2
