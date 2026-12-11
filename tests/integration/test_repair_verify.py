from hashlib import sha256
import json
from subprocess import CompletedProcess
from types import SimpleNamespace

import pytest

from embedpilot import repair_verify
from embedpilot.cli import main


@pytest.mark.parametrize(
    "candidate,exit_code,status",
    [("fixed", 0, "review_pending"), ("regression", 1, "validation_failed")],
)
def test_repair_verify_assesses_and_saves_bound_evidence(
    tmp_path, monkeypatch, capsys, candidate, exit_code, status,
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(repair_verify, "sys", SimpleNamespace(platform="linux"))
    fixture = tmp_path / "tests/fixtures/controlled-repair"
    fixture.mkdir(parents=True)
    patch = fixture / ("candidate.patch" if candidate == "fixed" else "regression.patch")
    patch.write_bytes(b"controlled patch")
    toolchain = tmp_path / "toolchain"
    compiler = toolchain / "usr/bin/tcc"
    compiler.parent.mkdir(parents=True)
    compiler.touch()
    evidence = {
        "baseline": {"build": 0, "default": 1, "explicit": 0},
        "candidate": {"build": 0, "default": 0, "explicit": exit_code},
        "patch_sha256": sha256(patch.read_bytes()).hexdigest(),
    }

    def simulate(argv, *, input, **options):
        assert argv[:3] == ["/bin/sh", "-s", "--"]
        assert argv[-1] == str(patch)
        assert b"bwrap" in input
        assert options["check"] is True
        return CompletedProcess(argv, 0, stdout=json.dumps(evidence).encode())

    monkeypatch.setattr(repair_verify.subprocess, "run", simulate)
    output = tmp_path / "evidence.json"
    args = [
        "repair-verify", "--candidate", candidate, "--toolchain", str(toolchain),
        "--evidence-out", str(output),
    ]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["status"] == status
    assert json.loads(output.read_bytes()) == evidence

    assert main(args) == 2
    assert "repair_verify_output_unavailable" in capsys.readouterr().err
    assert json.loads(output.read_bytes()) == evidence
