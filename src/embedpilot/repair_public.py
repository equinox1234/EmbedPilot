"""Run one reviewed upstream C function against independent mocked calls."""

from difflib import unified_diff
from hashlib import sha256
import json
from pathlib import Path

from embedpilot.corpus import read_snapshot
from embedpilot.errors import RagError
from embedpilot.repair_verify import verify_candidate


_BASE = "5c14f13944ec7394a61a7680dcb462056c4321e3"
_SOURCE_SHA = "35e51b104a9378be473cf58095a8e4e9cbeb505140e13f8a69f766d32fd82713"
_OLD = "        if (rc <= 0) {\n            /* Timeout or fail */\n"
_NEW = (
    "        if (rc == 0) {\n"
    "            errno = ETIMEDOUT;\n"
    "        }\n"
    "        if (rc <= 0) {\n"
)
_PREFIX = """\
#include <errno.h>
#include <stddef.h>
#include <sys/select.h>
#include <sys/socket.h>

int fixture_connect(int, const struct sockaddr *, socklen_t);
int fixture_select(int, fd_set *, fd_set *, fd_set *, struct timeval *);
int fixture_getsockopt(int, int, int, void *, socklen_t *);
#define connect fixture_connect
#define select fixture_select
#define getsockopt fixture_getsockopt

"""
_SUFFIX = """
int check_connect(void)
{
    const struct timeval wait = {1, 0};
    return _connect(3, NULL, 0, &wait);
}
"""


def run_public_case(source: Path, toolchain: Path, output: Path) -> dict:
    try:
        raw = read_snapshot(source, 64 * 1024)
    except (OSError, ValueError):
        raise RagError("repair_public_input_invalid", 2) from None
    if sha256(raw).hexdigest() != _SOURCE_SHA:
        raise RagError("repair_public_source_mismatch", 2)

    upstream = raw.decode("utf-8")
    begin = upstream.index("static int _connect(int sockfd,")
    end = upstream.index("\n/* Establishes a modbus TCP connection", begin)
    original = _PREFIX + upstream[begin:end] + _SUFFIX
    if original.count(_OLD) != 1:
        raise RagError("repair_public_source_mismatch", 2)
    changed = original.replace(_OLD, _NEW)
    output = output.resolve()
    try:
        output.mkdir()
    except OSError:
        raise RagError("repair_task_output_unavailable", 2) from None
    fixture = output / "input"
    fixture.mkdir()
    checker = Path(__file__).with_name("_libmodbus_checker.c").read_bytes()
    (fixture / "retry.c").write_bytes(original.encode("utf-8"))
    (fixture / "check_retry.c").write_bytes(checker)
    patch = output / "candidate.patch"
    patch.write_bytes("".join(unified_diff(
        original.splitlines(keepends=True), changed.splitlines(keepends=True),
        fromfile="a/retry.c", tofile="b/retry.c",
    )).encode("utf-8"))
    evidence = output / "evidence.json"
    result = verify_candidate(toolchain, evidence, fixture, patch)
    context = {"task_id": "libmodbus-756", "base_sha": _BASE, "checker_sha256": sha256(checker).hexdigest()}
    bound = {"patch_sha256": result["patch_sha256"], "task": context, **result["checks"]}
    evidence.write_text(json.dumps(bound) + "\n", encoding="utf-8")
    report = {
        **result, "task": context, "source_sha256": _SOURCE_SHA,
        "path": "src/modbus-tcp.c", "function": "_connect",
        "root_cause": "When select timed out with return value 0, _connect left errno as EINPROGRESS.",
        "check_names": {"default": "timeout_errno", "explicit": "select_failure_errno"},
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
