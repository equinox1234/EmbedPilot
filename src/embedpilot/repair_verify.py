"""Run and assess the repository's fixed C repair samples."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from embedpilot.errors import RagError
from embedpilot.repair_review import review_repair


_PATCHES = {"fixed": "candidate.patch", "regression": "regression.patch"}


def verify_repair(toolchain: Path, evidence_out: Path, candidate: str) -> dict:
    fixture = (Path.cwd() / "tests/fixtures/controlled-repair").resolve()
    patch = fixture / _PATCHES[candidate]
    return verify_candidate(toolchain, evidence_out, fixture, patch)


def verify_candidate(toolchain: Path, evidence_out: Path, fixture: Path, patch: Path) -> dict:
    if sys.platform != "linux":
        raise RagError("repair_verify_linux_required", 2)
    if not patch.is_file() or not (toolchain / "usr/bin/tcc").is_file():
        raise RagError("repair_verify_input_missing", 2)
    if evidence_out.exists() or not evidence_out.parent.is_dir():
        raise RagError("repair_verify_output_unavailable", 2)

    # The host shell runs only the launcher shipped with EmbedPilot.
    launcher = Path(__file__).with_name("_repair_isolated.sh").read_text(encoding="utf-8")
    try:
        run = subprocess.run(
            ["/bin/sh", "-s", "--", str(toolchain.resolve()), str(fixture), str(patch)],
            input=launcher.encode("utf-8"), stdout=subprocess.PIPE, check=True, timeout=35,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
        )
    except subprocess.TimeoutExpired:
        raise RagError("repair_verify_timeout", 4) from None
    except (OSError, subprocess.CalledProcessError):
        raise RagError("repair_verify_execution_failed", 4) from None

    with TemporaryDirectory() as directory:
        pending = Path(directory) / "evidence.json"
        pending.write_bytes(run.stdout)
        result = review_repair(pending, patch)
    try:
        with evidence_out.open("xb") as handle:
            handle.write(run.stdout)
    except OSError:
        raise RagError("repair_verify_output_unavailable", 2) from None
    return result
