"""Assess results from the controlled retry-limit repair sample."""

from hashlib import sha256
import json
from pathlib import Path
import re

from embedpilot.corpus import read_snapshot
from embedpilot.errors import RagError


_CHECKS = {"build", "default", "explicit"}


def _validate_run(run) -> None:
    if not isinstance(run, dict) or run.keys() != _CHECKS or type(run["build"]) is not int:
        raise RagError("invalid_repair_evidence", 2)
    for check in ("default", "explicit"):
        code = run[check]
        if run["build"] == 0:
            if type(code) is not int:
                raise RagError("invalid_repair_evidence", 2)
        elif code is not None:
            raise RagError("invalid_repair_evidence", 2)


def review_repair(path: Path, patch: Path | None = None) -> dict:
    try:
        evidence = json.loads(read_snapshot(path, 4096))
    except (OSError, ValueError, RecursionError):
        raise RagError("invalid_repair_evidence", 2) from None
    if not isinstance(evidence, dict) or evidence.keys() not in (
        {"baseline", "candidate"}, {"baseline", "candidate", "patch_sha256"},
    ):
        raise RagError("invalid_repair_evidence", 2)
    digest = _verify_patch(evidence, patch)
    baseline, candidate = evidence["baseline"], evidence["candidate"]
    _validate_run(baseline)
    _validate_run(candidate)

    if baseline["build"] != 0:
        status, reason = "validation_blocked", "baseline_build_failed"
    elif candidate["build"] != 0:
        status, reason = "validation_blocked", "candidate_build_failed"
    elif any(run[check] not in (0, 1) for run in (baseline, candidate) for check in ("default", "explicit")):
        status, reason = "validation_blocked", "check_execution_failed"
    elif baseline["default"] == 0:
        status, reason = "validation_failed", "defect_not_reproduced"
    elif baseline["explicit"] != 0:
        status, reason = "validation_failed", "baseline_regression_check_failed"
    elif candidate["default"] != 0:
        status, reason = "validation_failed", "defect_not_fixed"
    elif candidate["explicit"] != 0:
        status, reason = "validation_failed", "regression_detected"
    else:
        status, reason = "review_pending", "checks_passed"
    return {
        "status": status, "reason": reason, "patch_sha256": digest,
        "checks": {"baseline": baseline, "candidate": candidate},
    }


def _verify_patch(evidence: dict, patch: Path | None) -> str | None:
    if "patch_sha256" not in evidence:
        if patch is not None:
            raise RagError("repair_patch_evidence_required", 2)
        return None
    digest = evidence["patch_sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise RagError("invalid_repair_evidence", 2)
    if patch is None:
        raise RagError("repair_patch_required", 2)
    try:
        actual = sha256(read_snapshot(patch, 64 * 1024)).hexdigest()
    except (OSError, ValueError):
        raise RagError("invalid_repair_patch", 2) from None
    if actual != digest:
        raise RagError("repair_patch_mismatch", 2)
    return digest


def approve_repair(path: Path, patch: Path, confirmed_digest: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{64}", confirmed_digest):
        raise RagError("invalid_repair_approval_digest", 2)
    review = review_repair(path, patch)
    if review["status"] != "review_pending":
        raise RagError("repair_not_ready_for_approval", 2)
    if review["patch_sha256"] != confirmed_digest:
        raise RagError("repair_approval_digest_mismatch", 2)
    return {
        "status": "approved",
        "patch_sha256": confirmed_digest,
        "checks": review["checks"],
    }


def check_premerge(evidence: Path, patch: Path, approval_path: Path) -> dict:
    try:
        approval = json.loads(read_snapshot(approval_path, 4096))
    except (OSError, ValueError, RecursionError):
        raise RagError("invalid_repair_approval", 2) from None

    match approval:
        case {
            "status": "approved", "patch_sha256": str(digest),
            "checks": dict(checks), "trace_id": str(approval_trace_id), **extra,
        } if not extra and re.fullmatch(r"[0-9a-f]{32}", approval_trace_id):
            pass
        case _:
            raise RagError("invalid_repair_approval", 2)

    expected = approve_repair(evidence, patch, digest)
    # Compare JSON values strictly so booleans cannot stand in for integer exit codes.
    if checks != expected["checks"] or any(
        type(code) is not int for run in checks.values() for code in run.values()
    ):
        raise RagError("repair_approval_checks_mismatch", 2)
    return {
        "status": "premerge_passed",
        "patch_sha256": digest,
        "approval_trace_id": approval_trace_id,
    }
