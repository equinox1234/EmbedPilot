from io import StringIO
import json
from pathlib import Path

from embedpilot.adapters.c_parser import CFunctionParser
from embedpilot.cli import main
from embedpilot.code_calls import find_code_calls
from embedpilot.config import Budget, Settings
from embedpilot.domain import DocumentSource
from embedpilot.tracing import Tracer


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "code-rag"


def test_cli_shows_call_site_and_possible_definition(capsys):
    assert main([
        "code-calls", "--corpus", str(FIXTURES), "--function", "default_baud_rate",
    ]) == 0
    streams = capsys.readouterr()
    call, = json.loads(streams.out)["calls"]
    assert (call["caller"], call["callee"], call["path"], call["line"]) == (
        "default_baud_rate", "default_baud_rate_impl", "serial_config.c", 9,
    )
    assert call["status"] == "candidate"
    assert call["candidates"] == [
        {"name": "default_baud_rate_impl", "path": "serial_config.c", "start_line": 4, "is_static": True},
    ]
    assert "default_baud_rate_impl" not in streams.err


def test_call_analysis_keeps_nested_calls_but_skips_preprocessor_conditions():
    source = b"""int outer(void) {
#if defined(FEATURE)
    return target(inner());
#else
    return 0;
#endif
}
"""
    definitions, calls = CFunctionParser().analyze_calls(DocumentSource("demo.c", source))
    assert [site.name for site in definitions] == ["outer"]
    assert [(site.direct_name, site.line) for site in calls] == [("target", 3), ("inner", 3)]


def test_unknown_indirect_and_duplicate_targets_are_labeled(tmp_path):
    (tmp_path / "first.c").write_text(
        "int match(void){return 1;}\n"
        "int outer(int (*fn)(void)){return match() + ext() + (*fn)();}\n",
        encoding="utf-8",
    )
    (tmp_path / "second.c").write_text("int match(void){return 2;}\n", encoding="utf-8")
    (tmp_path / "private.c").write_text("static int ext(void){return 0;}\n", encoding="utf-8")

    calls = find_code_calls(tmp_path, "outer", Budget(Settings()), Tracer(StringIO()))
    assert [(call.callee, call.status) for call in calls] == [
        ("match", "ambiguous"),
        ("ext", "unresolved"),
        ("(*fn)", "indirect"),
    ]
    assert [site.path for site in calls[0].candidates] == ["first.c", "second.c"]
    assert calls[1].candidates == calls[2].candidates == ()


def test_cli_rejects_unknown_caller(capsys):
    assert main(["code-calls", "--corpus", str(FIXTURES), "--function", "missing"]) == 2
    assert "unknown_c_caller" in capsys.readouterr().err
