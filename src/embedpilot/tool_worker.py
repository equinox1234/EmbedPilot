"""Run a trusted local worker under a hard, process-level deadline."""

import json
import os
from pathlib import Path
import signal
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile

from embedpilot.errors import RagError


_MAX_RESPONSE_BYTES = 64 * 1024


def _run_in_process_group(command, source, response, timeout, env):
    with source.open("rb") as request, subprocess.Popen(
        command, stdin=request, stdout=response, stderr=subprocess.DEVNULL,
        env=env, start_new_session=True,
    ) as process:
        try:
            return process.wait(timeout=timeout)
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def run_local_worker(command: tuple[str, ...], request: dict, timeout: float) -> list[dict]:
    # Temporary files avoid waiting on a pipe that another process could hold open.
    # The command is selected by trusted application code, never by the request.
    env = {
        key: value for key, value in os.environ.items()
        if key.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR"}
    }
    try:
        with TemporaryDirectory() as directory, TemporaryFile() as response:
            source = Path(directory) / "request.json"
            source.write_text(json.dumps(request), encoding="ascii")
            if os.name == "nt":
                from embedpilot.windows_worker import run_in_job

                code = run_in_job(command, source, response, timeout, env)
            else:
                code = _run_in_process_group(command, source, response, timeout, env)
            if code != 0:
                raise subprocess.CalledProcessError(code, command)
            response.seek(0)
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
    except subprocess.TimeoutExpired:
        raise TimeoutError from None
    except (OSError, subprocess.CalledProcessError):
        raise RagError("agent_worker_failed", 4) from None

    try:
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise ValueError
        outcome = json.loads(raw)
        if outcome.get("error") == "invalid_agent_log":
            raise RagError("invalid_agent_log", 2)
        results = outcome["results"]
        if not isinstance(results, list) or not all(isinstance(item, dict) for item in results):
            raise ValueError
        return results
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
        raise RagError("agent_invalid_worker_response", 4) from None
