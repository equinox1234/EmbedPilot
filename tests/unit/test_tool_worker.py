from dataclasses import replace
from io import StringIO
import subprocess
import sys

import pytest

from embedpilot.agent_tools import ToolRegistry, ToolSpec
from embedpilot.config import Budget, Settings
from embedpilot.errors import RagError
from embedpilot.tool_worker import run_local_worker
from embedpilot.tracing import Tracer


def test_stuck_worker_is_killed_reaped_and_next_tool_still_runs(monkeypatch, tmp_path):
    children = []
    started = tmp_path / "started"
    original_popen = subprocess.Popen

    def record_process(*args, **kwargs):
        process = original_popen(*args, **kwargs)
        children.append(process)
        return process

    monkeypatch.setattr(subprocess, "Popen", record_process)
    stuck = (
        sys.executable, "-I", "-c",
        "import sys,time; from pathlib import Path; "
        "Path(sys.argv[1]).open('a').write('started'+chr(10)); time.sleep(60)",
        str(started),
    )
    healthy = (sys.executable, "-I", "-c", 'print(\'{"results":[{"ok":true}]}\')')
    registry = ToolRegistry()
    registry.register("stuck", ToolSpec(lambda query, timeout: run_local_worker(stuck, {}, timeout)))
    registry.register("healthy", ToolSpec(lambda query, timeout: run_local_worker(healthy, {}, timeout)))
    budget = Budget(replace(Settings(), call_timeout=2.0, command_timeout=12.0))
    trace = Tracer(StringIO())

    with pytest.raises(RagError, match="agent_tool_timeout"):
        registry.execute("stuck", {"query": "test"}, budget, trace)
    assert started.read_text().splitlines() == ["started", "started"]
    assert len(children) == 2 and all(child.poll() not in (None, 0) for child in children)
    assert registry.execute("healthy", {"query": "test"}, budget, trace) == [{"ok": True}]
    assert children[-1].poll() == 0


def test_bad_worker_payload_is_reported_without_echoing_worker_content():
    command = (sys.executable, "-I", "-c", 'print("private-canary")')
    with pytest.raises(RagError, match="^agent_invalid_worker_response$"):
        run_local_worker(command, {}, 3)
