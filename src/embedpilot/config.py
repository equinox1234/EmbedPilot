"""Small-corpus defaults and per-command budget accounting."""

from dataclasses import dataclass, field
from time import monotonic

from embedpilot.errors import RagError


@dataclass(frozen=True)
class Settings:
    top_k: int = 3
    max_top_k: int = 20
    max_files: int = 32
    max_entries: int = 256
    max_total_bytes: int = 20 * 1024 * 1024
    max_chunks: int = 512
    embedding_batch: int = 64
    max_embedding_batches: int = 8
    prompt_bytes: int = 4096
    output_bytes: int = 512
    call_timeout: float = 10.0
    command_timeout: float = 60.0

    def check_top_k(self, k: int) -> None:
        if not 1 <= k <= self.max_top_k:
            raise RagError("invalid_top_k", 2)


@dataclass
class Budget:
    settings: Settings
    started: float = field(default_factory=monotonic)
    document_batches: int = 0

    def remaining(self) -> float:
        remaining = self.settings.command_timeout - (monotonic() - self.started)
        if remaining <= 0:
            raise RagError("command_timeout", 4)
        return remaining

    def call_timeout(self) -> float:
        return min(self.remaining(), self.settings.call_timeout)

    def document_batch_timeout(self) -> float:
        if self.document_batches >= self.settings.max_embedding_batches:
            raise RagError("embedding_batch_budget", 3)
        timeout = self.call_timeout()
        self.document_batches += 1
        return timeout
