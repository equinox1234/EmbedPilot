import json

from embedpilot.cli import main


def test_benchmark_import_does_not_expose_gold_patches(tmp_path, capsys):
    row = {
        "instance_id": "owner__repo-42", "repo": "owner/repo", "base_commit": "a" * 40,
        "problem_statement": "Example issue", "patch": "gold patch", "test_patch": "hidden test",
    }
    path = tmp_path / "benchmark.jsonl"
    path.write_text(json.dumps(row), encoding="utf-8")
    assert main(["repair-import", "--dataset", str(path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["cases"] == [{
        "instance_id": row["instance_id"], "repo": row["repo"], "base_sha": row["base_commit"],
        "description": row["problem_statement"], "execution": "profile_required",
    }]
