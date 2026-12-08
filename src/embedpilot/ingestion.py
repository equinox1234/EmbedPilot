"""Build a complete in-memory snapshot from an authorized corpus."""

from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from embedpilot.adapters.chunker import ChunkSettings, RecursiveCharacterChunker
from embedpilot.adapters.document_parser import LocalDocumentParser
from embedpilot.adapters.vector_store import FaissVectorStore, IndexSnapshot
from embedpilot.config import Budget
from embedpilot.corpus import read_corpus
from embedpilot.errors import RagError
from embedpilot.ports import EmbeddingProvider
from embedpilot.tracing import Tracer


def ingest(
    root: Path,
    provider: EmbeddingProvider,
    store: FaissVectorStore,
    budget: Budget,
    tracer: Tracer,
) -> IndexSnapshot:
    settings = budget.settings
    parser = LocalDocumentParser()
    chunker = RecursiveCharacterChunker()
    chunk_settings = ChunkSettings()
    documents = []
    chunks = []

    with tracer.span("ingest"):
        for source in read_corpus(root, settings, budget, parser.max_file_bytes):
            with tracer.span("parse"):
                bounded = replace(parser, pdf_timeout=min(parser.pdf_timeout, budget.remaining()))
                document = bounded.parse(source)
                documents.append((document.source_path, document.content_sha256))
            with tracer.span("chunk"):
                chunks.extend(chunker.split(document, chunk_settings))
                if len(chunks) > settings.max_chunks:
                    raise RagError("chunk_budget", 3)

        vectors = []
        for offset in range(0, len(chunks), settings.embedding_batch):
            batch = chunks[offset:offset + settings.embedding_batch]
            with tracer.span("embed_documents"):
                timeout = budget.document_batch_timeout()
                produced = provider.embed_documents(tuple(chunk.text for chunk in batch), timeout=timeout)
                budget.remaining()
                if len(produced) != len(batch):
                    raise RagError("embedding_batch_mismatch", 3)
                vectors.extend(produced)

        digest = sha256(json.dumps(documents, ensure_ascii=True).encode("ascii")).hexdigest()
        with tracer.span("index"):
            budget.remaining()
            return store.build(
                tuple(chunks),
                tuple(vectors),
                provider.profile,
                corpus_digest=digest,
                chunking_profile=(chunk_settings.size, chunk_settings.overlap),
            )
