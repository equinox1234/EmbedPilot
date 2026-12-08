"""Split parsed document segments while preserving original character offsets."""

from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
import json
import re

from embedpilot.domain import Chunk, Document, Segment, SourceRef


_SEPARATOR_PATTERNS = (
    re.compile(r"(?:\r\n|\r(?!\n)|\n)[^\S\r\n]*(?:\r\n|\r(?!\n)|\n)"),
    re.compile(r"\r\n|[\n\r]"),
    re.compile(r"[。！？；]|[.!?;](?=\s|$)"),
)
_CHUNKER_VERSION = "recursive-character-v1"


@dataclass(frozen=True)
class ChunkSettings:
    size: int = 512
    overlap: int = 64

    def __post_init__(self) -> None:
        if not 0 <= self.overlap < self.size:
            raise ValueError("Chunk settings must satisfy 0 <= overlap < size")


class RecursiveCharacterChunker:
    def split(self, document: Document, settings: ChunkSettings = ChunkSettings()) -> list[Chunk]:
        chunks = []
        for segment in document.segments:
            for start, end in self._ranges(segment.text, settings):
                chunks.append(self._make_chunk(document, segment, settings, start, end))
        return chunks

    @staticmethod
    def _ranges(text: str, settings: ChunkSettings) -> Iterator[tuple[int, int]]:
        # Choose the highest-priority separator that advances beyond the overlap.
        start = covered_end = 0
        while start < len(text):
            limit = min(start + settings.size, len(text))
            end = limit
            if limit < len(text):
                minimum_end = max(covered_end, start + settings.overlap)
                for pattern in _SEPARATOR_PATTERNS:
                    boundary = None
                    for match in pattern.finditer(text, start, limit):
                        boundary = match.end()
                    if boundary is not None and boundary > minimum_end:
                        end = boundary
                        break

            window = text[start:end]
            trimmed_end = start + len(window.rstrip())
            if trimmed_end > covered_end:
                trimmed_start = end - len(window.lstrip())
                yield trimmed_start, trimmed_end

            if end == len(text):
                break
            start, covered_end = end - settings.overlap, end

    @staticmethod
    def _make_chunk(
        document: Document, segment: Segment, settings: ChunkSettings, start: int, end: int
    ) -> Chunk:
        identity = (
            document.document_id,
            document.parser_version,
            segment.segment_id,
            _CHUNKER_VERSION,
            settings.size,
            settings.overlap,
            start,
            end,
        )
        chunk_id = sha256(json.dumps(identity, separators=(",", ":")).encode("utf-8")).hexdigest()
        source = SourceRef(
            source_path=document.source_path,
            content_sha256=document.content_sha256,
            segment_id=segment.segment_id,
            page=segment.page,
            start=start,
            end=end,
        )
        return Chunk(chunk_id, document.document_id, segment.text[start:end], source)
