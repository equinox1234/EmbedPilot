"""Allowlisted JSON trace events, with no corpus text or credentials."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from time import monotonic
from typing import TextIO
from uuid import uuid4

from embedpilot.errors import DocumentParseError, RagError


class Tracer:
    def __init__(self, sink: TextIO) -> None:
        self.trace_id = uuid4().hex
        self._sink = sink
        self._stack: list[str] = []

    @contextmanager
    def span(self, operation: str, *, retrieval: dict | None = None, agent: dict | None = None) -> Iterator[None]:
        parent = self._stack[-1] if self._stack else None
        span_id = uuid4().hex
        started = monotonic()
        error_code = None
        self._stack.append(span_id)
        try:
            yield
        except (RagError, DocumentParseError) as error:
            error_code = error.code
            raise
        except SystemExit as error:
            if error.code:
                error_code = "internal_error"
            raise
        except BaseException:
            error_code = "internal_error"
            raise
        finally:
            self._stack.pop()
            event = {
                "time": datetime.now(timezone.utc).isoformat(),
                "operation": operation,
                "trace_id": self.trace_id,
                "span_id": span_id,
                "parent_span_id": parent,
                "duration_ms": round((monotonic() - started) * 1000, 3),
                "status": "error" if error_code else "ok",
                "error_code": error_code,
            }
            if retrieval is not None:
                event["retrieval"] = retrieval
            if agent is not None:
                event["agent"] = agent
            print(json.dumps(event), file=self._sink)
