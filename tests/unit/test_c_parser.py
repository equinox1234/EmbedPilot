import json
from pathlib import Path

import pytest

from embedpilot.adapters.c_parser import CFunctionParser
from embedpilot.cli import main
from embedpilot.domain import DocumentSource
from embedpilot.errors import RagError


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "code-rag"


def test_c_functions_preserve_line_and_byte_offsets():
    path = FIXTURES / "serial_config.c"
    source = path.read_bytes()
    functions = CFunctionParser().extract(DocumentSource(f"nested/{path.name}", source))

    assert [(item.name, item.start_line, item.end_line) for item in functions] == [
        ("default_baud_rate_impl", 4, 6),
        ("default_baud_rate", 8, 10),
    ]
    for item in functions:
        assert item.path == "nested/serial_config.c"
        assert source[item.start_byte:item.end_byte].decode("utf-8") == item.text
        assert item.text.endswith("}")


def test_pointer_and_parenthesized_declarators_use_the_function_name():
    content = b"int *get_value(void) { return 0; }\nint (read_value)(void) { return 1; }"
    functions = CFunctionParser().extract(DocumentSource("demo.H", content))
    assert [item.name for item in functions] == ["get_value", "read_value"]


def test_prototypes_and_function_pointer_variables_are_not_functions():
    content = b"int f(void);\nint (*callback)(void);"
    assert CFunctionParser().extract(DocumentSource("demo.h", content)) == ()


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("demo.c", b"int broken( {", "invalid_c_syntax"),
        ("demo.c", bytes([255]), "invalid_c_utf8"),
        ("demo.py", b"int f(void) { return 1; }", "unsupported_c_source"),
    ],
)
def test_bad_source_returns_a_stable_error(name, content, code):
    with pytest.raises(RagError, match=code):
        CFunctionParser().extract(DocumentSource(name, content))


def test_symbols_cli_returns_source_locations(capsys):
    assert main(["symbols", "--corpus", str(FIXTURES)]) == 0
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    assert [(f["name"], f["path"], f["start_line"]) for f in result["functions"]] == [
        ("default_baud_rate_impl", "serial_config.c", 4),
        ("default_baud_rate", "serial_config.c", 8),
    ]
    assert '"operation": "parse_c"' in streams.err
    assert "return 9600;" not in streams.err
