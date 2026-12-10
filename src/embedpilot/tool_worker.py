"""Run a trusted local worker under a hard, process-level deadline."""

import json
import os
import subprocess
from tempfile import TemporaryFile

from embedpilot.errors import RagError


_MAX_RESPONSE_BYTES = 64 * 1024


def run_local_worker(command: tuple[str, ...], request: dict, timeout: float) -> list[dict]:
    # Temporary files avoid waiting on a pipe that another process could hold open.
    # The command is selected by trusted application code, never by the request.
    env = {
        key: value for key, value in os.environ.items()
        if key.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR"}
    }
    try:
        with TemporaryFile() as source, TemporaryFile() as response:
            source.write(json.dumps(request).encode("ascii"))
            source.seek(0)
            subprocess.run(
                command, stdin=source, stdout=response, stderr=subprocess.DEVNULL,
                timeout=timeout, env=env, check=True,
            )
            response.seek(0)
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
    except subprocess.TimeoutExpired:
        # subprocess.run has killed the timed-out child and waited for it.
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
