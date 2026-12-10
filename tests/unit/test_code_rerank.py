from io import StringIO

from embedpilot.adapters.c_parser import FunctionSlice
from embedpilot.code_search import CodeHit, rerank_code_hits
from embedpilot.config import Budget, Settings
from embedpilot.tracing import Tracer


def hit(name, start, text):
    function = FunctionSlice(name, "demo.c", 1, 1, start, start + len(text), text)
    return CodeHit(function, 0.02)


def test_reranker_uses_rare_terms_and_preserves_input_order_on_ties():
    first = hit("generic_check", 10, "generic check")
    other = hit("second_check", 0, "generic check")
    implementation = hit("impl", 30, "generic check 115200")

    ranked = rerank_code_hits(
        "check 115200", (first, other, implementation), 3, Budget(Settings()), Tracer(StringIO())
    )

    assert [result.function.name for result in ranked] == ["impl", "generic_check", "second_check"]
    assert [result.score for result in ranked] == [4, 1, 1]
    assert ranked[0].matched_terms == ("115200", "check")


def test_exact_symbol_name_can_promote_the_requested_function():
    caller = hit("check_status", 0, "check_status read_value() return 100 200")
    target = hit("read_value", 55, "read_value return 0")
    ranked = rerank_code_hits(
        "read_value 100 200", (caller, target), 1, Budget(Settings()), Tracer(StringIO())
    )
    assert ranked[0].function == target.function
