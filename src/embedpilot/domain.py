"""Shared data structures for document RAG."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentSource:
    """A snapshot of bytes from a file already authorized for ingestion."""

    relative_path: str
    content: bytes


@dataclass(frozen=True)
class Segment:
    segment_id: str
    text: str
    page: int | None = None


@dataclass(frozen=True)
class Document:
    document_id: str
    source_path: str
    content_sha256: str
    parser_version: str
    segments: tuple[Segment, ...]


@dataclass(frozen=True)
class SourceRef:
    source_path: str
    content_sha256: str
    segment_id: str
    page: int | None
    start: int
    end: int


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    document_id: str
    text: str
    source: SourceRef

    @property
    def segment_id(self) -> str:
        return self.source.segment_id

    @property
    def start(self) -> int:
        return self.source.start

    @property
    def end(self) -> int:
        return self.source.end


@dataclass(frozen=True)
class EmbeddingProfile:
    provider: str
    model: str
    dimension: int
    document_mode: str
    query_mode: str


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


@dataclass(frozen=True)
class GenerationResult:
    answer: str | None
    evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Citation:
    chunk_id: str
    source: SourceRef
    excerpt: str


@dataclass(frozen=True)
class AnswerResult:
    status: str
    answer: str
    citations: tuple[Citation, ...]
    trace_id: str
