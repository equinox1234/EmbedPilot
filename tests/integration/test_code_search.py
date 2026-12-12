import json
from pathlib import Path

from embedpilot.cli import main


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "code-rag"


def test_code_search_returns_ranked_functions_and_citations(capsys):
    assert main([
        "code-search", "--corpus", str(FIXTURES), "--query", "默认波特率在哪里设置？",
    ]) == 0
    streams = capsys.readouterr()
    hits = json.loads(streams.out)["hits"]
    assert [hit["function"]["name"] for hit in hits] == [
        "default_baud_rate_impl",
        "default_baud_rate",
    ]
    assert hits[0]["score"] == hits[1]["score"] == 9
    assert hits[0]["matched_terms"] == ["baud", "default", "rate"]
    assert [(
        hit["function"]["path"], hit["function"]["start_line"], hit["function"]["end_line"]
    ) for hit in hits] == [
        ("serial_config.c", 4, 6),
        ("serial_config.c", 8, 10),
    ]
    assert "9600" in hits[0]["function"]["text"]
    assert "return 9600;" not in streams.err


def test_code_search_matches_a_body_only_term_and_limits_results(capsys):
    assert main([
        "code-search", "--corpus", str(FIXTURES), "--query", "9600", "--top-k", "1",
    ]) == 0
    hit, = json.loads(capsys.readouterr().out)["hits"]
    assert hit["function"]["name"] == "default_baud_rate_impl"
    assert hit["score"] == 1


def test_code_search_empty_match_and_invalid_k(capsys):
    assert main([
        "code-search", "--corpus", str(FIXTURES), "--query", "battery",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["hits"] == []
    assert main([
        "code-search", "--corpus", str(FIXTURES), "--query", "baud", "--top-k", "0",
    ]) == 2
    assert "invalid_top_k" in capsys.readouterr().err


def test_vector_mode_ranks_the_same_functions_with_cosine_scores(capsys):
    assert main([
        "code-search", "--corpus", str(FIXTURES), "--query", "默认波特率在哪里设置？",
        "--mode", "vector", "--top-k", "2",
    ]) == 0
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    assert result["mode"] == "vector"
    first, second = result["hits"]
    assert first["function"]["name"] == "default_baud_rate"
    assert first["function"]["path"] == "serial_config.c"
    assert first["function"]["start_line"] == 8
    assert second["function"]["name"] == "default_baud_rate_impl"
    assert second["function"]["start_line"] == 4
    assert 0 < second["score"] < first["score"] <= 1.000001
    assert '"operation": "retrieve_c_vectors"' in streams.err


def test_vector_mode_respects_top_k(capsys):
    assert main([
        "code-search", "--corpus", str(FIXTURES), "--query", "默认波特率在哪里设置？",
        "--mode", "vector", "--top-k", "1",
    ]) == 0
    hit, = json.loads(capsys.readouterr().out)["hits"]
    assert hit["function"]["name"] == "default_baud_rate"


def test_vector_mode_handles_source_with_no_functions(tmp_path, capsys):
    (tmp_path / "serial.h").write_text("int default_baud_rate(void);\n", encoding="utf-8")
    assert main([
        "code-search", "--corpus", str(tmp_path), "--query", "baud", "--mode", "vector",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["hits"] == []


def test_hybrid_mode_deduplicates_candidates_and_keeps_source_locations(capsys):
    assert main([
        "code-search", "--corpus", str(FIXTURES), "--query", "默认波特率在哪里设置？",
        "--mode", "hybrid", "--top-k", "2",
    ]) == 0
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    assert result["mode"] == "hybrid"
    first, second = result["hits"]
    assert first["score"] == second["score"]
    assert [hit["function"]["start_line"] for hit in (first, second)] == [4, 8]
    assert first["function"]["path"] == "serial_config.c"
    assert '"operation": "retrieve_c_hybrid"' in streams.err


def test_rerank_cli_promotes_a_function_and_preserves_its_location(capsys):
    assert main([
        "code-search", "--corpus", str(FIXTURES.parent / "code-rag-multi"),
        "--query", "Which function computes the retry delay in milliseconds?",
        "--mode", "rerank", "--top-k", "1",
    ]) == 0
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    assert result["mode"] == "rerank"
    hit, = result["hits"]
    assert hit["function"]["name"] == "retry_delay_ms"
    assert hit["function"]["path"] == "retry.c"
    assert hit["function"]["start_line"] == 10
    assert '"operation": "rerank_c_candidates"' in streams.err


def test_code_retrieval_trace_records_candidate_ids_without_source(capsys):
    query = "private-search-canary 9600"
    assert main([
        "code-search", "--corpus", str(FIXTURES), "--query", query, "--top-k", "1",
    ]) == 0
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    events = [json.loads(line) for line in streams.err.splitlines()]
    event, = (item for item in events if item["operation"] == "code_search")
    assert event["duration_ms"] >= 0
    assert event["trace_id"] == result["trace_id"]
    assert event["retrieval"]["mode"] == "keyword"
    candidate, = event["retrieval"]["candidates"]
    assert candidate["rank"] == 1 and len(candidate["id"]) == 64
    assert candidate["score"] == result["hits"][0]["score"]
    assert candidate.keys() == {"rank", "id", "score"}
    assert event["retrieval"].keys() == {"mode", "k", "candidates"}
    assert query not in streams.err
    assert "return 9600;" not in streams.err
    assert "serial_config.c" not in streams.err
