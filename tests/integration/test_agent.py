import json
from pathlib import Path

from embedpilot.cli import main


CORPUS = Path(__file__).resolve().parents[1] / "fixtures" / "code-rag"


def test_agent_finds_code_and_returns_source_evidence(capsys):
    assert main(["agent", "--corpus", str(CORPUS), "--question", "哪个函数写了 9600？"]) == 0
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    assert result["status"] == "answered"
    assert result["tool_calls"] == ["code-search"]
    citation, = result["citations"]
    assert citation["name"] == "default_baud_rate_impl"
    assert (citation["path"], citation["start_line"], citation["end_line"]) == ("serial_config.c", 4, 6)
    assert "return 9600;" in citation["excerpt"]
    assert "return 9600;" not in streams.err


def test_agent_does_not_scan_sources_for_a_greeting(capsys, tmp_path):
    assert main(["agent", "--corpus", str(tmp_path / "missing"), "--question", "你好"]) == 0
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    assert result["status"] == "clarification"
    assert result["tool_calls"] == result["citations"] == []
    assert "scan_c_symbols" not in streams.err


def test_agent_combines_log_and_code_tools_and_remembers_context(capsys):
    log = CORPUS.parent / "agent-demo.txt"
    assert main([
        "agent", "--corpus", str(CORPUS), "--log", str(log),
        "--question", "查找写了 9600 的函数和故障日志",
        "--question", "刚才它在哪里？",
    ]) == 0
    streams = capsys.readouterr()
    first, second = json.loads(streams.out)["turns"]
    assert first["task"] == second["task"] == "diagnostic"
    assert first["tool_calls"] == second["tool_calls"] == ["code-search", "log-inspect"]
    assert second["turn"] == 2
    assert second["transitions"] == ["planning", "tools", "answering", "done"]
    assert {item["kind"] for item in second["citations"]} == {"code", "log"}
    assert second["context_bytes"] <= 4096
    assert "retry budget exhausted" not in streams.err
    assert '"operation": "isolated_log_tool"' in streams.err
    assert streams.err.count('"operation": "index_c_vectors"') == 1


def test_agent_denies_repair_without_invoking_tools(capsys):
    assert main(["agent", "--question", "修改函数实现"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["task"] == "repair"
    assert result["status"] == "read_only"
    assert result["tool_calls"] == []


def test_agent_evaluation_checks_actual_tool_selection_and_arguments(capsys):
    assert main([
        "agent-eval", "--corpus", str(CORPUS),
        "--log", str(CORPUS.parent / "agent-demo.txt"),
        "--dataset", str(CORPUS.parent / "agent-evaluation.json"),
        "--docs", str(CORPUS.parent / "document-rag" / "markdown"),
    ]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["passed"] == result["count"] == 6


def test_agent_can_route_to_document_qa_with_pdf_citation(capsys):
    assert main([
        "agent", "--docs", str(CORPUS.parent / "document-rag" / "pdf"),
        "--question", "文档里记录的波特率是多少？",
    ]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["task"] == "qa"
    assert result["tool_calls"] == ["document-ask"]
    assert result["citations"][0]["page"] == 2
    assert "9600" in result["answer"]
