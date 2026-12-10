import pytest

from embedpilot.adapters.c_parser import FunctionSlice
from embedpilot.code_search import CodeHit, fuse_code_rankings


def function(name, start):
    return FunctionSlice(name, "demo.c", 1, 1, start, start + 1, name)


def test_rrf_uses_ranks_and_counts_the_same_function_from_both_lists():
    shared = function("shared", 8)
    keyword_only = function("keyword_only", 1)
    vector_only = function("vector_only", 12)
    ranked = fuse_code_rankings(
        (CodeHit(keyword_only, 100), CodeHit(shared, 1, ("shared",))),
        (CodeHit(vector_only, 0.99), CodeHit(shared, 0.01)),
        3,
    )

    assert [hit.function for hit in ranked] == [shared, keyword_only, vector_only]
    assert ranked[0].score == pytest.approx(2 / 62)
    assert ranked[0].matched_terms == ("shared",)
    assert ranked[1].score == ranked[2].score == pytest.approx(1 / 61)


def test_rrf_keeps_a_hit_when_only_one_retriever_found_it():
    only = function("only", 0)
    hits = fuse_code_rankings((), (CodeHit(only, 0.4),), 1)
    assert len(hits) == 1
    assert hits[0].function == only
    assert hits[0].score == pytest.approx(1 / 61)
