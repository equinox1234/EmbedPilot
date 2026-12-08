"""Deterministic, local model substitutes for exercising the document RAG pipeline."""

from hashlib import blake2b
import re

from embedpilot.domain import EmbeddingProfile, GenerationResult, Hit
from embedpilot.ports import Vector


_ALIASES = (
    (re.compile(r"波特率|baud(?:\s+rate)?", re.IGNORECASE), "baud"),
    (re.compile(r"校验位|parity", re.IGNORECASE), "parity"),
    (re.compile(r"串口|serial\s+port", re.IGNORECASE), "serialport"),
)
_TOKEN = re.compile(r"[a-z]+[0-9]*|[0-9]+|[^\W\d_]", re.IGNORECASE)
_BAUD = re.compile(r"(?:波特率.{0,8}?(\d+))|(?:(\d+)\s+baud\b)", re.IGNORECASE)
_SERIAL = re.compile(r"(?:串口|serial\s+port)\s+(COM\d+)", re.IGNORECASE)


class FakeEmbedding:
    profile = EmbeddingProfile("offline", "lexical-hash-v1", 256, "lexical", "lexical")

    def embed_documents(self, texts: tuple[str, ...], *, timeout: float) -> tuple[Vector, ...]:
        return tuple(self._embed(text) for text in texts)

    def embed_query(self, question: str, *, timeout: float) -> Vector:
        return self._embed(question)

    def _embed(self, text: str) -> Vector:
        normalized = text.casefold()
        for pattern, label in _ALIASES:
            normalized = pattern.sub(f" {label} ", normalized)
        vector = [0.0] * self.profile.dimension
        for token in _TOKEN.findall(normalized) or [normalized]:
            digest = blake2b(token.encode(), digest_size=4).digest()
            slot = int.from_bytes(digest, "big") % len(vector)
            vector[slot] += 4.0 if token in {"baud", "parity", "serialport"} else 1.0
        return tuple(vector)


class FakeLLM:
    """Recognize two fixture facts and abstain on unsupported questions."""

    def generate(
        self, question: str, evidence: tuple[Hit, ...], *, output_limit: int, timeout: float
    ) -> GenerationResult:
        if _ALIASES[1][0].search(question):
            return GenerationResult(None)
        if _ALIASES[0][0].search(question):
            pattern = _BAUD
        elif _ALIASES[2][0].search(question):
            pattern = _SERIAL
        else:
            return GenerationResult(None)

        for hit in evidence:
            match = pattern.search(hit.chunk.text)
            if match:
                answer = next(group for group in match.groups() if group is not None)
                if len(answer) <= output_limit:
                    return GenerationResult(answer, (hit.chunk.chunk_id,))
        return GenerationResult(None)
