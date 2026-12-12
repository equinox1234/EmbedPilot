"""Generate bounded numeric repairs for the trusted retry-limit profile."""

from difflib import unified_diff
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from embedpilot.corpus import read_snapshot
from embedpilot.errors import RagError
from embedpilot.repair_verify import verify_candidate
from embedpilot.tracing import Tracer


_FIXTURE = "tests/fixtures/controlled-repair"
_CHECKER_DIGEST = "4e073430220a21074e689fe4b9b5f398e56e65f5c833c3da6ec4941064e25be6"
_SOURCE = re.compile(
    r"int retry_limit\(int configured\)\n\{\n"
    r"    return configured < 0 \? ([0-9]{1,2}) : configured;\n\}\n"
)


def read_task(path: Path) -> dict:
    try:
        task = json.loads(read_snapshot(path, 4096))
    except (OSError, ValueError, RecursionError):
        raise RagError("repair_task_invalid", 2) from None
    match task:
        case {
            "task_id": str(task_id), "description": str(description), "base_sha": str(base),
            "profile": "retry-limit", "direction_hint": "increase" | "decrease", **extra,
        } if (
            not extra and re.fullmatch(r"[a-z0-9-]{1,48}", task_id)
            and re.fullmatch(r"[0-9a-f]{40}", base)
            and 0 < len(description.strip().encode("utf-8", errors="replace")) <= 1024
        ):
            return task
    raise RagError("repair_task_invalid", 2)


def _read_git_blob(repo: Path, revision: str, name: str) -> bytes:
    git = shutil.which("git")
    if not git:
        raise RagError("repair_git_unavailable", 2)
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")
    command = [git, "-C", str(repo.resolve()), "cat-file"]
    object_name = f"{revision}:{_FIXTURE}/{name}"
    try:
        size = subprocess.check_output([*command, "-s", object_name], env=env, stderr=subprocess.DEVNULL, timeout=5)
        if not 0 < int(size) <= 4096:
            raise ValueError
        return subprocess.check_output(
            [*command, "blob", object_name], env=env, stderr=subprocess.DEVNULL, timeout=5,
        )
    except (ValueError, OSError, subprocess.SubprocessError):
        raise RagError("repair_base_unavailable", 2) from None


def _save_report(output: Path, report: dict) -> None:
    pending = output / ".report.json.tmp"
    pending.write_text(json.dumps(report, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    pending.replace(output / "report.json")


def retry_patch(original: str, changed: str) -> bytes:
    if not _SOURCE.fullmatch(original) or not _SOURCE.fullmatch(changed) or original == changed:
        raise RagError("repair_profile_source_denied", 2)
    return "".join(unified_diff(
        original.splitlines(keepends=True), changed.splitlines(keepends=True),
        fromfile="a/retry.c", tofile="b/retry.c",
    )).encode("ascii")


def run_repair(
    manifest: Path, repo: Path, toolchain: Path, output: Path, attempts: int, tracer: Tracer,
) -> dict:
    task = read_task(manifest)
    output = output.resolve()
    try:
        output.mkdir()
    except OSError:
        raise RagError("repair_task_output_unavailable", 2) from None
    report = {
        **task, "trace_id": tracer.trace_id, "status": "created", "transitions": ["created"],
        "attempts": [], "generator": "retry-limit-neighbor-v1",
    }
    _save_report(output, report)

    def advance(status: str) -> None:
        report["status"] = status
        report["transitions"].append(status)
        _save_report(output, report)

    try:
        with tracer.span("repair_collect_evidence"):
            source = _read_git_blob(repo, task["base_sha"], "retry.c")
            checker = _read_git_blob(repo, task["base_sha"], "check_retry.c")
            original = source.decode("ascii", errors="replace")
            found = _SOURCE.fullmatch(original)
            if not found or sha256(checker).hexdigest() != _CHECKER_DIGEST:
                raise RagError("repair_profile_source_denied", 2)
            value = int(found[1])
            workspace = output / "input"
            workspace.mkdir()
            (workspace / "retry.c").write_bytes(source)
            (workspace / "check_retry.c").write_bytes(checker)
            report["root_cause"] = {
                "path": f"{_FIXTURE}/retry.c", "line": 3,
                "detail": f"The fallback returns {value}; explicit settings bypass the fallback.",
            }
            report["checker_sha256"] = _CHECKER_DIGEST
            advance("evidence_ready")

        direction = 1 if task["direction_hint"] == "increase" else -1
        proposals = [value + direction * offset for offset in (1, -1, 2, -2)]
        proposals = [candidate for candidate in proposals if 0 <= candidate <= 99]
        for number, candidate in enumerate(proposals[:attempts], 1):
            with tracer.span("repair_candidate"):
                modified = original[:found.start(1)] + str(candidate) + original[found.end(1):]
                patch = output / f"candidate-{number}.patch"
                patch.write_bytes(retry_patch(original, modified))
                evidence = output / f"evidence-{number}.json"
                entry = {"number": number, "proposed_default": candidate, "patch": patch.name}
                report["attempts"].append(entry)
                advance("patch_ready")

            with tracer.span("repair_validate"):
                advance("validating")
                decision = verify_candidate(toolchain, evidence, workspace, patch)
                context = {
                    "task_id": task["task_id"], "base_sha": task["base_sha"],
                    "checker_sha256": _CHECKER_DIGEST,
                }
                bound = {"patch_sha256": decision["patch_sha256"], "task": context, **decision["checks"]}
                pending_evidence = evidence.with_suffix(".tmp")
                pending_evidence.write_text(json.dumps(bound) + "\n", encoding="utf-8")
                pending_evidence.replace(evidence)
                entry.update(review=decision, evidence=evidence.name)
            if decision["status"] != "validation_failed" or decision["reason"] != "defect_not_fixed":
                report["reason"] = decision["reason"]
                advance(decision["status"])
                return report
            advance("candidate_rejected")

        report["reason"] = "attempt_limit"
        advance("validation_failed")
        return report
    except RagError as error:
        report["reason"] = error.code
        advance("validation_blocked")
        raise
