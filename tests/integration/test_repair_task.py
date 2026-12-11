from io import StringIO
from hashlib import sha256
import json
from pathlib import Path

import pytest

from embedpilot import repair_task
from embedpilot.errors import RagError
from embedpilot.tracing import Tracer


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/controlled-repair"


@pytest.mark.parametrize("limit,status,proposals", [
    (1, "validation_failed", [1]),
    (2, "review_pending", [1, 3]),
])
def test_repair_task_saves_attempts_and_recovers_from_a_wrong_hint(
    tmp_path, monkeypatch, limit, status, proposals,
):
    def read_blob(repo, revision, name):
        assert len(revision) == 40
        return (FIXTURE / name).read_bytes()

    def verify(toolchain, evidence, workspace, patch):
        assert (workspace / "retry.c").read_bytes() == (FIXTURE / "retry.c").read_bytes()
        evidence.write_text("{}", encoding="utf-8")
        passed = "+    return configured < 0 ? 3 : configured;" in patch.read_text()
        return {
            "status": "review_pending" if passed else "validation_failed",
            "reason": "checks_passed" if passed else "defect_not_fixed",
            "patch_sha256": sha256(patch.read_bytes()).hexdigest(),
            "checks": {
                "baseline": {"build": 0, "default": 1, "explicit": 0},
                "candidate": {"build": 0, "default": 0 if passed else 1, "explicit": 0},
            },
        }

    monkeypatch.setattr(repair_task, "_read_git_blob", read_blob)
    monkeypatch.setattr(repair_task, "verify_candidate", verify)
    out = tmp_path / "results"
    report = repair_task.run_repair(
        FIXTURE / "retry-task.json", tmp_path, tmp_path, out, limit, Tracer(StringIO()),
    )
    assert report["status"] == status
    assert [attempt["proposed_default"] for attempt in report["attempts"]] == proposals
    assert json.loads((out / "report.json").read_text()) == report
    assert report["root_cause"]["line"] == 3
    evidence = json.loads((out / f"evidence-{limit}.json").read_text())
    assert evidence["task"]["base_sha"] == report["base_sha"]
    assert "candidate_rejected" in report["transitions"]
    with pytest.raises(RagError, match="repair_task_output_unavailable"):
        repair_task.run_repair(
            FIXTURE / "retry-task.json", tmp_path, tmp_path, out, limit, Tracer(StringIO()),
        )


def test_repair_task_refuses_source_outside_reviewed_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(repair_task, "_read_git_blob", lambda *args: b"different source")
    out = tmp_path / "results"
    with pytest.raises(RagError, match="repair_profile_source_denied"):
        repair_task.run_repair(
            FIXTURE / "retry-task.json", tmp_path, tmp_path, out, 2, Tracer(StringIO()),
        )
    assert json.loads((out / "report.json").read_text())["status"] == "validation_blocked"
