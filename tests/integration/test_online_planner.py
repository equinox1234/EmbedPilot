import json
from pathlib import Path
import socket
from unittest.mock import MagicMock

import pytest

from embedpilot.adapters import openai_planner
from embedpilot.cli import main


CORPUS = Path(__file__).resolve().parents[1] / "fixtures" / "code-rag"
QUESTION = "Which function sets the default baud rate?"
COMMAND = ["agent", "--corpus", str(CORPUS), "--question", QUESTION]
ONLINE = [*COMMAND, "--openai-model", "test-model"]
KEY = "example-key-for-mock-only"


def response(plan):
    return json.dumps({"status": "completed", "output": [
        {"type": "reasoning"},
        {"type": "message", "content": [{"type": "output_text", "text": json.dumps(plan)}]},
    ]}).encode()


@pytest.fixture
def simulated_openai(monkeypatch):
    def network_denied(*args, **kwargs):
        pytest.fail("online planner test attempted a real network connection")

    monkeypatch.setattr(socket.socket, "connect", network_denied)
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    transport = MagicMock(spec=openai_planner.HTTPSConnection)
    factory = MagicMock(return_value=transport)
    monkeypatch.setattr(openai_planner, "HTTPSConnection", factory)
    reply = transport.getresponse.return_value.__enter__.return_value
    reply.status = 200
    reply.read.return_value = response({"route": "source"})
    return factory, transport, reply


@pytest.mark.parametrize("runtime", ["handwritten", "langgraph"])
def test_online_route_uses_original_query_and_keeps_corpus_local(runtime, simulated_openai, capsys):
    if runtime == "langgraph":
        pytest.importorskip("langgraph")
    factory, transport, _ = simulated_openai
    assert main([*ONLINE, "--runtime", runtime]) == 0
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    assert result["plan"] == [{"tool": "code-search", "arguments": {"query": QUESTION}}]
    assert result["citations"][0]["path"] == "serial_config.c"
    assert result["status"] == "answered"
    factory.assert_called_once()
    assert factory.call_args.args == ("api.openai.com",)
    transport.request.assert_called_once()
    method, path, body, headers = transport.request.call_args.args
    assert (method, path) == ("POST", "/v1/responses")
    assert headers["Authorization"] == f"Bearer {KEY}"
    payload = json.loads(body)
    assert set(payload) == {"model", "instructions", "input", "store", "max_output_tokens", "text"}
    assert payload["input"] == QUESTION
    assert payload["store"] is False
    assert payload["max_output_tokens"] == 128
    assert payload["text"]["format"]["schema"]["properties"]["route"]["enum"] == [
        "clarify", "read_only", "source",
    ]
    assert str(CORPUS) not in body.decode()
    assert "serial_config.c" not in body.decode()
    assert KEY not in streams.out + streams.err
    transport.close.assert_called_once()


@pytest.mark.parametrize("plan", [
    {"route": "shell"}, {"route": "logs"}, {"route": "source", "query": "substitute"},
])
def test_invalid_route_stops_before_tool_execution(plan, simulated_openai, capsys):
    _, transport, reply = simulated_openai
    reply.read.return_value = response(plan)
    assert main(ONLINE) == 4
    streams = capsys.readouterr()
    assert streams.out == ""
    assert "online_agent_invalid_response" in streams.err
    assert "agent_tool_call" not in streams.err
    transport.request.assert_called_once()


@pytest.mark.parametrize("payload", [b"{", b'{"status":"incomplete","output":[]}', b" " * (64 * 1024 + 1)])
def test_invalid_provider_response_cannot_run_tools(payload, simulated_openai, capsys):
    _, _, reply = simulated_openai
    reply.read.return_value = payload
    assert main(ONLINE) == 4
    streams = capsys.readouterr()
    assert streams.out == ""
    assert "online_agent_invalid_response" in streams.err
    assert "agent_tool_call" not in streams.err


@pytest.mark.parametrize("failure,code", [(302, "online_agent_http_error"), (429, "online_agent_http_error"),
                                           (TimeoutError, "online_agent_timeout")])
def test_provider_failure_is_not_retried(failure, code, simulated_openai, capsys):
    _, transport, reply = simulated_openai
    if failure is TimeoutError:
        transport.getresponse.side_effect = TimeoutError
    else:
        reply.status = failure
    assert main(ONLINE) == 4
    assert code in capsys.readouterr().err
    transport.request.assert_called_once()
    transport.close.assert_called_once()


def test_offline_default_and_online_guards(simulated_openai, monkeypatch, capsys):
    factory, _, _ = simulated_openai
    assert main(COMMAND) == 0
    assert main([*ONLINE, "--question", "Follow-up"]) == 2
    assert "online_agent_single_question" in capsys.readouterr().err
    assert main(["agent", "--openai-model", "test-model", "--question", "Please fix this code"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "read_only"
    monkeypatch.delenv("OPENAI_API_KEY")
    assert main(ONLINE) == 2
    assert "online_agent_key_required" in capsys.readouterr().err
    factory.assert_not_called()


def test_maas_uses_separate_key_and_chat_completions(simulated_openai, monkeypatch, capsys):
    factory, transport, reply = simulated_openai
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    assert main([*COMMAND, "--maas"]) == 2
    factory.assert_not_called()
    capsys.readouterr()
    monkeypatch.setenv("DASHSCOPE_API_KEY", "mock-maas-key")
    reply.read.return_value = json.dumps({"choices": [{
        "finish_reason": "stop", "message": {"content": '{"route":"source"}'},
    }]}).encode()
    assert main([*COMMAND, "--maas"]) == 0
    assert json.loads(capsys.readouterr().out)["citations"][0]["path"] == "serial_config.c"
    factory.assert_called_once()
    assert factory.call_args.args == ("dashscope.aliyuncs.com",)
    transport.request.assert_called_once()
    method, path, body, headers = transport.request.call_args.args
    assert (method, path) == ("POST", "/compatible-mode/v1/chat/completions")
    assert headers["Authorization"] == "Bearer mock-maas-key"
    assert json.loads(body)["model"] == "deepseek-v4.1-flash-1017"
    assert json.loads(body)["messages"][-1]["content"] == QUESTION
