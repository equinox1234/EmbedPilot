import json
from pathlib import Path
import subprocess
import sys


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "code-rag" / "serial_config.c"


def run(*args):
    return subprocess.run(
        [sys.executable, "-I", "-m", "embedpilot.cli", *map(str, args)],
        capture_output=True, text=True, check=False, timeout=20,
    )


def test_saved_code_index_reuses_vectors_in_new_process(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    source = corpus / FIXTURE.name
    source.write_bytes(FIXTURE.read_bytes())
    index = tmp_path / "index.json"
    build = run("code-index", "--corpus", corpus, "--output", index)
    assert build.returncode == 0, build.stderr
    assert json.loads(build.stdout)["function_count"] == 2
    args = ("code-search", "--corpus", corpus, "--query", "9600", "--mode", "vector")
    fresh = run(*args)
    cached = run(*args, "--index", index)
    assert fresh.returncode == cached.returncode == 0, cached.stderr
    assert json.loads(fresh.stdout)["hits"] == json.loads(cached.stdout)["hits"]
    assert '"operation": "load_c_index"' in cached.stderr
    assert '"operation": "embed_c_functions"' not in cached.stderr

    source.write_bytes(source.read_bytes().replace(b"9600", b"19200"))
    stale = run(*args, "--index", index)
    assert stale.returncode == 3
    assert "stale_code_index" in stale.stderr


def test_existing_output_is_preserved_and_malformed_index_is_rejected(tmp_path):
    index = tmp_path / "index.json"
    index.write_bytes(b"invalid json")
    build = run("code-index", "--corpus", FIXTURE.parent, "--output", index)
    assert build.returncode == 2
    assert "code_index_exists" in build.stderr
    assert index.read_bytes() == b"invalid json"

    search = run(
        "code-search", "--corpus", FIXTURE.parent, "--query", "9600",
        "--mode", "vector", "--index", index,
    )
    assert search.returncode == 3
    assert "invalid_code_index" in search.stderr


def test_saved_index_is_reused_by_hybrid_and_rerank(tmp_path):
    index = tmp_path / "index.json"
    build = run("code-index", "--corpus", FIXTURE.parent, "--output", index)
    assert build.returncode == 0, build.stderr
    for mode in ("hybrid", "rerank"):
        args = ("code-search", "--corpus", FIXTURE.parent, "--query", "9600", "--mode", mode)
        fresh = run(*args)
        cached = run(*args, "--index", index)
        assert fresh.returncode == cached.returncode == 0, cached.stderr
        assert json.loads(fresh.stdout)["hits"] == json.loads(cached.stdout)["hits"]
        assert '"operation": "load_c_index"' in cached.stderr
        assert '"operation": "embed_c_functions"' not in cached.stderr
