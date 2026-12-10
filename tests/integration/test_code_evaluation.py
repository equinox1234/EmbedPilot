import json
from pathlib import Path

from embedpilot.cli import main


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def code_eval(dataset, *options):
    return main([
        "code-eval", "--corpus", str(FIXTURES / "code-rag"),
        "--dataset", str(dataset), *options,
    ])


def test_code_eval_reports_complementary_top_one_hits_and_builds_index_once(capsys):
    assert code_eval(FIXTURES / "code-evaluation.json") == 0
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    assert result["k"] == 1
    assert result["case_count"] == 3
    assert result["keyword_hits"] == result["vector_hits"] == result["hybrid_hits"] == 2
    assert result["keyword_hit_rate"] == result["vector_hit_rate"] == result["hybrid_hit_rate"] == 2 / 3
    assert [(row["keyword"]["hit"], row["vector"]["hit"], row["hybrid"]["hit"]) for row in result["queries"]] == [
        (True, False, True),
        (False, True, False),
        (True, True, True),
    ]
    assert streams.err.count('"operation": "index_c_vectors"') == 1
    assert streams.err.count('"operation": "embed_c_functions"') == 1


def test_code_eval_can_measure_top_two(capsys):
    assert code_eval(FIXTURES / "code-evaluation.json", "--top-k", "2") == 0
    result = json.loads(capsys.readouterr().out)
    assert result["k"] == 2
    assert result["keyword_hits"] == result["vector_hits"] == result["hybrid_hits"] == 3


def test_code_eval_rejects_a_label_that_no_longer_matches_source(tmp_path, capsys):
    data = json.loads((FIXTURES / "code-evaluation.json").read_text(encoding="utf-8"))
    data["cases"][0]["expected"][0]["start_line"] = 99
    path = tmp_path / "stale.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert code_eval(path) == 2
    streams = capsys.readouterr()
    assert not streams.out
    assert "unknown_code_eval_label" in streams.err


def test_multifile_code_eval_reports_gains_and_regressions_from_reranking(capsys):
    assert main([
        "code-eval", "--corpus", str(FIXTURES / "code-rag-multi"),
        "--dataset", str(FIXTURES / "code-evaluation-multi.json"),
    ]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["hybrid_hits"] == 5
    assert result["rerank_hits"] == result["keyword_hits"] == 6
    improved = [row["query_id"] for row in result["queries"] if row["rerank"]["hit"] and not row["hybrid"]["hit"]]
    regressed = [row["query_id"] for row in result["queries"] if row["hybrid"]["hit"] and not row["rerank"]["hit"]]
    assert improved == ["retry-guard", "retry-backoff"]
    assert regressed == ["serial-default"]
