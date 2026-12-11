from hashlib import sha256
import json

import pytest

from embedpilot.cli import main


@pytest.mark.parametrize(
    "changes,status,reason",
    [
        ({}, "review_pending", "checks_passed"),
        ({"baseline": {"default": 0}}, "validation_failed", "defect_not_reproduced"),
        ({"baseline": {"explicit": 1}}, "validation_failed", "baseline_regression_check_failed"),
        ({"candidate": {"default": 1}}, "validation_failed", "defect_not_fixed"),
        ({"candidate": {"explicit": 1}}, "validation_failed", "regression_detected"),
        ({"candidate": {"explicit": 2}}, "validation_blocked", "check_execution_failed"),
        (
            {"candidate": {"build": 1, "default": None, "explicit": None}},
            "validation_blocked", "candidate_build_failed",
        ),
    ],
)
def test_repair_review_gate(tmp_path, capsys, changes, status, reason):
    path = tmp_path / "evidence.json"
    evidence = {
        "baseline": {"build": 0, "default": 1, "explicit": 0},
        "candidate": {"build": 0, "default": 0, "explicit": 0},
    }
    for phase, patch in changes.items():
        evidence[phase].update(patch)
    path.write_text(json.dumps(evidence), encoding="utf-8")

    assert main(["repair-review", "--evidence", str(path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert (result["status"], result["reason"]) == (status, reason)
    assert result["checks"] == evidence
    assert result["patch_sha256"] is None


def test_repair_review_rejects_incomplete_evidence(tmp_path, capsys):
    path = tmp_path / "evidence.json"
    path.write_text('{"candidate":{"build":0,"default":0,"explicit":0}}', encoding="utf-8")
    assert main(["repair-review", "--evidence", str(path)]) == 2
    streams = capsys.readouterr()
    assert streams.out == ""
    assert "invalid_repair_evidence" in streams.err


def test_repair_review_rejects_evidence_after_patch_changes(tmp_path, capsys):
    patch = tmp_path / "candidate.patch"
    patch.write_bytes(b"fixed patch")
    digest = sha256(patch.read_bytes()).hexdigest()
    evidence = tmp_path / "evidence.json"
    evidence.write_text(json.dumps({
        "baseline": {"build": 0, "default": 1, "explicit": 0},
        "candidate": {"build": 0, "default": 0, "explicit": 0},
        "patch_sha256": digest,
    }), encoding="utf-8")
    args = ["repair-review", "--evidence", str(evidence)]
    assert main(args) == 2
    assert "repair_patch_required" in capsys.readouterr().err

    args += ["--patch", str(patch)]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert (result["status"], result["patch_sha256"]) == ("review_pending", digest)

    patch.write_bytes(b"changed patch")
    assert main(args) == 2
    streams = capsys.readouterr()
    assert streams.out == ""
    assert "repair_patch_mismatch" in streams.err


@pytest.mark.parametrize(
    "case,error",
    [
        ("approved", None),
        ("different_confirmation", "repair_approval_digest_mismatch"),
        ("invalid_confirmation", "invalid_repair_approval_digest"),
        ("changed_patch", "repair_patch_mismatch"),
        ("failed_regression", "repair_not_ready_for_approval"),
        ("unbound_evidence", "repair_patch_evidence_required"),
    ],
)
def test_repair_approval_requires_explicit_confirmation_and_passing_bound_evidence(
    tmp_path, capsys, case, error,
):
    patch = tmp_path / "candidate.patch"
    patch.write_bytes(b"fixed patch")
    confirmed = sha256(patch.read_bytes()).hexdigest()
    evidence = {
        "baseline": {"build": 0, "default": 1, "explicit": 0},
        "candidate": {"build": 0, "default": 0, "explicit": 0},
        "patch_sha256": confirmed,
    }
    if case == "different_confirmation":
        confirmed = "0" * 64
    elif case == "invalid_confirmation":
        confirmed = "yes"
    elif case == "changed_patch":
        patch.write_bytes(b"changed patch")
    elif case == "failed_regression":
        evidence["candidate"]["explicit"] = 1
    elif case == "unbound_evidence":
        evidence.pop("patch_sha256")
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(evidence), encoding="utf-8")

    code = main([
        "repair-approve", "--evidence", str(path), "--patch", str(patch),
        "--confirm-sha256", confirmed,
    ])
    streams = capsys.readouterr()
    if error is not None:
        assert code == 2
        assert streams.out == ""
        assert error in streams.err
    else:
        assert code == 0
        record = json.loads(streams.out)
        assert (record["status"], record["patch_sha256"]) == ("approved", confirmed)


@pytest.mark.parametrize(
    "case,error",
    [
        ("matching", None),
        ("changed_patch", "repair_patch_mismatch"),
        ("changed_approval_digest", "repair_approval_digest_mismatch"),
        ("different_approval_checks", "repair_approval_checks_mismatch"),
        ("boolean_exit_code", "repair_approval_checks_mismatch"),
        ("failing_evidence", "repair_not_ready_for_approval"),
        ("unapproved", "invalid_repair_approval"),
        ("missing_approval", "invalid_repair_approval"),
    ],
)
def test_repair_premerge_checks_approval_evidence_and_patch(tmp_path, capsys, case, error):
    patch = tmp_path / "candidate.patch"
    patch.write_bytes(b"fixed patch")
    digest = sha256(patch.read_bytes()).hexdigest()
    evidence = {
        "baseline": {"build": 0, "default": 1, "explicit": 0},
        "candidate": {"build": 0, "default": 0, "explicit": 0},
        "patch_sha256": digest,
    }
    evidence_path = tmp_path / "evidence.json"
    evidence_path.write_text(json.dumps(evidence), encoding="utf-8")
    common = ["--evidence", str(evidence_path), "--patch", str(patch)]
    assert main(["repair-approve", *common, "--confirm-sha256", digest]) == 0
    approval = json.loads(capsys.readouterr().out)
    approval_path = tmp_path / "approval.json"

    if case == "changed_patch":
        patch.write_bytes(b"changed patch")
    elif case == "changed_approval_digest":
        approval["patch_sha256"] = "0" * 64
    elif case == "different_approval_checks":
        approval["checks"]["candidate"]["explicit"] = 1
    elif case == "boolean_exit_code":
        approval["checks"]["candidate"]["explicit"] = False
    elif case == "failing_evidence":
        evidence["candidate"]["explicit"] = 1
        evidence_path.write_text(json.dumps(evidence), encoding="utf-8")
    elif case == "unapproved":
        approval["status"] = "review_pending"
    if case != "missing_approval":
        approval_path.write_text(json.dumps(approval), encoding="utf-8")

    code = main(["repair-premerge", *common, "--approval", str(approval_path)])
    streams = capsys.readouterr()
    if error is not None:
        assert code == 2
        assert streams.out == ""
        assert json.loads(streams.err.splitlines()[-1])["error_code"] == error
    else:
        assert code == 0
        result = json.loads(streams.out)
        assert result["status"] == "premerge_passed"
        assert result["patch_sha256"] == digest
        assert result["approval_trace_id"] == approval["trace_id"]
