"""Provider contracts for offline runs and future explicitly configured adapters."""

from typing import Protocol

from embedpilot.domain import EmbeddingProfile, GenerationResult, Hit


type Vector = tuple[float, ...]


class EmbeddingProvider(Protocol):
    @property
    def profile(self) -> EmbeddingProfile: ...

    def embed_documents(self, texts: tuple[str, ...], *, timeout: float) -> tuple[Vector, ...]: ...

    def embed_query(self, question: str, *, timeout: float) -> Vector: ...


class LLMProvider(Protocol):
    def generate(
        self, question: str, evidence: tuple[Hit, ...], *, output_limit: int, timeout: float
    ) -> GenerationResult: ...
