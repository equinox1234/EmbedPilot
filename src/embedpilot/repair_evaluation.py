"""Compare bounded repair runs and import external benchmark metadata."""

import json
from pathlib import Path
import re

from embedpilot.corpus import read_snapshot
from embedpilot.errors import RagError
from embedpilot.repair_task import read_task, run_repair
from embedpilot.tracing import Tracer


def evaluate_repairs(
    manifests: list[Path], repo: Path, toolchain: Path, output: Path, tracer: Tracer,
) -> dict:
    if not 1 <= len(manifests) <= 4:
        raise RagError("repair_eval_case_limit", 2)
    tasks = [read_task(path) for path in manifests]
    if len({task["task_id"] for task in tasks}) != len(tasks):
        raise RagError("repair_eval_duplicate_task", 2)
    try:
        output.mkdir()
    except OSError:
        raise RagError("repair_task_output_unavailable", 2) from None

    cases = []
    for manifest, task in zip(manifests, tasks, strict=True):
        outcomes = {}
        for mode, attempts in (("single_attempt", 1), ("bounded_feedback", 2)):
            directory = output / f"{task['task_id']}-{mode}"
            try:
                run = run_repair(manifest, repo, toolchain, directory, attempts, tracer)
                outcomes[mode] = {
                    "status": run["status"], "reason": run["reason"],
                    "attempts": len(run["attempts"]), "report": f"{directory.name}/report.json",
                }
            except RagError as error:
                outcomes[mode] = {"status": "validation_blocked", "reason": error.code}
        cases.append({"task_id": task["task_id"], "base_sha": task["base_sha"], **outcomes})

    summary = {
        mode: {
            "passed": sum(case[mode]["status"] == "review_pending" for case in cases),
            "blocked": sum(case[mode]["status"] == "validation_blocked" for case in cases),
        }
        for mode in ("single_attempt", "bounded_feedback")
    }
    report = {"case_count": len(cases), "summary": summary, "cases": cases, "trace_id": tracer.trace_id}
    (output / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def import_swebench(path: Path) -> list[dict]:
    try:
        lines = read_snapshot(path, 1024 * 1024).decode("utf-8-sig").splitlines()
        if not 1 <= len(lines) <= 32:
            raise ValueError
        rows = [json.loads(line) for line in lines]
    except (OSError, ValueError, RecursionError):
        raise RagError("invalid_repair_benchmark", 2) from None
    cases = []
    for row in rows:
        match row:
            case {
                "instance_id": str(identifier), "repo": str(repo),
                "base_commit": str(revision), "problem_statement": str(description),
            } if (
                re.fullmatch(r"[a-zA-Z0-9_.-]{1,150}", identifier)
                and re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", repo)
                and re.fullmatch(r"[0-9a-f]{40}", revision)
                and 0 < len(description.strip()) <= 32768
            ):
                cases.append({
                    "instance_id": identifier, "repo": repo, "base_sha": revision,
                    "description": description, "execution": "profile_required",
                })
            case _:
                raise RagError("invalid_repair_benchmark", 2)
    if len({case["instance_id"] for case in cases}) != len(cases):
        raise RagError("invalid_repair_benchmark", 2)
    return cases
