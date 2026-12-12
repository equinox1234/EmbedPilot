from dataclasses import replace
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from embedpilot.adapters.offline_models import FakeEmbedding
from embedpilot.adapters.vector_store import FaissVectorStore
from embedpilot.cli import main
from embedpilot.config import Budget, Settings
from embedpilot.domain import GenerationResult
from embedpilot.errors import RagError
from embedpilot.ingestion import ingest
from embedpilot.query import answer_question
from embedpilot.tracing import Tracer


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "document-rag"
BAUD = "本实验台的波特率是多少？"


@pytest.mark.parametrize(
    ("corpus", "question", "status", "path", "page"),
    [
        ("markdown", BAUD, "answered", "modbus-demo.md", None),
        ("markdown", "本实验台使用什么校验位？", "insufficient_evidence", None, None),
        ("pdf", BAUD, "answered", "modbus-demo.pdf", 2),
    ],
)
def test_cli_qa_cases(capsys, corpus, question, status, path, page):
    assert main(["ask", "--corpus", str(FIXTURES / corpus), "--question", question]) == 0
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    assert result["status"] == status
    if path:
        assert result["answer"] == "9600"
        citation, = result["citations"]
        assert citation["source"]["source_path"] == path
        assert citation["source"]["page"] == page
        assert "9600" in citation["excerpt"]
        assert citation["source"]["end"] - citation["source"]["start"] == len(citation["excerpt"])
    else:
        assert result["citations"] == []
        assert "证据不足" in result["answer"]

    events = [json.loads(line) for line in streams.err.splitlines()]
    root, = (event for event in events if event["parent_span_id"] is None)
    assert root["operation"] == "command"
    ids = {event["span_id"] for event in events}
    assert {event["trace_id"] for event in events} == {result["trace_id"]}
    assert all(event["parent_span_id"] in ids for event in events if event is not root)
    assert {"parse", "chunk", "retrieve", "generate", "validate"} <= {
        event["operation"] for event in events
    }
    trace_fields = {
        "time", "operation", "trace_id", "span_id", "parent_span_id",
        "duration_ms", "status", "error_code",
    }
    assert all(event.keys() == trace_fields for event in events)
    assert question not in streams.err


def test_eval_recomputes_recall_and_uses_no_generation(capsys, tmp_path):
    record = json.loads((FIXTURES / "evaluation.json").read_text(encoding="utf-8"))
    queries = record["queries"]
    queries[0]["relevant_chunk_ids"] += queries[1]["relevant_chunk_ids"]
    dataset = tmp_path / "dataset.json"
    dataset.write_text(json.dumps(record), encoding="utf-8")

    code = main(["eval", "--corpus", str(FIXTURES / "pdf"), "--dataset", str(dataset), "--top-k", "1"])
    streams = capsys.readouterr()
    result = json.loads(streams.out)
    assert code == 0
    assert [record["recall_at_k"] for record in result["queries"]] == [0.5, 1.0]
    assert result["recall_at_k"] == 0.75
    assert '"operation": "generate"' not in streams.err


def test_eval_rejects_a_different_corpus(capsys):
    code = main([
        "eval", "--corpus", str(FIXTURES / "markdown"),
        "--dataset", str(FIXTURES / "evaluation.json"),
    ])
    streams = capsys.readouterr()
    assert code == 2
    assert not streams.out
    assert json.loads(streams.err.splitlines()[-1])["error_code"] == "dataset_corpus_mismatch"


def test_corpus_rejects_a_link_to_an_outside_file(capsys, tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("credential-canary", encoding="utf-8")
    os.link(outside, corpus / "alias.md")
    code = main(["ask", "--corpus", str(corpus), "--question", BAUD])
    streams = capsys.readouterr()
    assert code == 2
    assert not streams.out
    assert "credential-canary" not in streams.err
    assert json.loads(streams.err.splitlines()[-1])["error_code"] == "corpus_file_denied"


def test_corrupt_pdf_fails_without_exposing_path(capsys, tmp_path):
    (tmp_path / "secret-file-name.pdf").write_bytes(b"not a PDF")
    code = main(["ask", "--corpus", str(tmp_path), "--question", BAUD])
    streams = capsys.readouterr()
    assert code == 3
    assert not streams.out
    assert "secret-file-name" not in streams.err
    records = [json.loads(line) for line in streams.err.splitlines()]
    assert records[-1]["error_code"] == "invalid_pdf"
    assert any(row.get("operation") == "parse" and row["status"] == "error" for row in records)


def test_unknown_evidence_is_rejected():
    provider = FakeEmbedding()
    store = FaissVectorStore()
    tracer = Tracer(StringIO())
    budget = Budget(Settings())
    snapshot = ingest(FIXTURES / "markdown", provider, store, budget, tracer)

    class InvalidLLM:
        def generate(self, question, evidence, *, output_limit, timeout):
            return GenerationResult("9600", ("unseen-id",))

    with pytest.raises(RagError, match="invalid_generation_result"):
        answer_question(BAUD, snapshot, provider, InvalidLLM(), store, 3, budget, tracer)


def test_ninth_document_batch_is_blocked_before_the_adapter(tmp_path):
    class CountingEmbedding(FakeEmbedding):
        calls = 0

        def embed_documents(self, texts, *, timeout):
            self.calls += 1
            assert 0 < timeout <= 10
            return super().embed_documents(texts, timeout=timeout)

    for index in range(9):
        (tmp_path / f"file-{index}.md").write_text("offline", encoding="utf-8")
    provider = CountingEmbedding()
    settings = replace(Settings(), embedding_batch=1)
    with pytest.raises(RagError, match="embedding_batch_budget"):
        ingest(tmp_path, provider, FaissVectorStore(), Budget(settings), Tracer(StringIO()))
    assert provider.calls == 8


def test_pdf_memory_limit_is_effective_in_child():
    operation = """
from embedpilot.adapters._pdf_limits import PDF_MEMORY_BYTES, limit_pdf_memory
limit_pdf_memory()
try:
    bytearray(PDF_MEMORY_BYTES)
except MemoryError:
    raise SystemExit(0)
raise SystemExit(1)
"""
    worker = subprocess.run([sys.executable, "-I", "-c", operation], timeout=15, check=False)
    assert worker.returncode == 0
