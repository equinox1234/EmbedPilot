"""Registration and bounded execution of offline read-only tools."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
import re

from embedpilot.config import Budget
from embedpilot.corpus import read_snapshot
from embedpilot.errors import RagError
from embedpilot.tracing import Tracer


@dataclass(frozen=True)
class ToolSpec:
    handler: Callable[[str, float], list[dict]]
    read_only: bool = True


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, name: str, spec: ToolSpec) -> None:
        if name in self._tools:
            raise ValueError(f"Duplicate tool: {name}")
        self._tools[name] = spec

    def names(self) -> tuple[str, ...]:
        return tuple(self._tools)

    def execute(self, name: str, arguments: dict, budget: Budget, tracer: Tracer) -> list[dict]:
        spec = self._tools.get(name)
        if spec is None or not spec.read_only:
            raise RagError("agent_tool_denied", 2)
        if set(arguments) != {"query"}:
            raise RagError("agent_invalid_tool_arguments", 2)
        query = arguments["query"]
        if not isinstance(query, str) or not query.strip() or len(query.encode()) > 1024:
            raise RagError("agent_invalid_tool_arguments", 2)

        with tracer.span("agent_tool"):
            # Built-in adapters receive the remaining per-attempt timeout.
            # Retry only a transient timeout, and only once.
            for attempt in range(2):
                timeout = budget.call_timeout()
                deadline = monotonic() + timeout
                try:
                    result = spec.handler(query, timeout)
                    budget.remaining()
                    if monotonic() >= deadline:
                        raise TimeoutError
                    return result
                except TimeoutError:
                    if attempt == 1:
                        raise RagError("agent_tool_timeout", 4) from None
        raise AssertionError("Unreachable tool state")


_LEVEL = re.compile(r"\b(ERROR|FATAL|CRITICAL|WARN(?:ING)?)\b", re.IGNORECASE)


def inspect_log(path: Path, budget: Budget) -> list[dict]:
    try:
        text = read_snapshot(path, 256 * 1024).decode("utf-8-sig")
    except (OSError, ValueError):
        raise RagError("invalid_agent_log", 2) from None

    results = []
    for number, line in enumerate(text.splitlines(), 1):
        budget.remaining()
        match = _LEVEL.search(line)
        if match:
            results.append({"kind": "log", "path": path.name, "line": number,
                            "level": match[1].upper(), "excerpt": line[:400],
                            "excerpt_truncated": len(line) > 400})
    # Prefer failure lines, then warnings. Within each group preserve source order.
    results.sort(key=lambda item: item["level"].startswith("WARN"))
    return results[:5]
