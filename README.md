# EmbedPilot

EmbedPilot V0.1 is an offline Document RAG command-line tool for UTF-8 TXT, Markdown and text-layer PDFs. It retrieves evidence with FAISS, returns source citations and emits JSON trace events.

## Quick start

Use Python 3.13.1 and uv to install the locked environment.

```sh
uv sync --locked
uv run --locked embedpilot ask --corpus tests/fixtures/document-rag/pdf --question "本实验台的波特率是多少？"
uv run --locked embedpilot ask --corpus tests/fixtures/document-rag/markdown --question "本实验台使用什么校验位？"
uv run --locked embedpilot eval --corpus tests/fixtures/document-rag/pdf --dataset tests/fixtures/document-rag/evaluation.json --top-k 1
uv run --locked pytest
```

The first command to `ask` should answer `9600` and cite physical page 2. The second should return `insufficient_evidence` with an empty citations list. The bundled two-query evaluation should report `recall_at_k: 1.0` at K=1. Successful results go to stdout. Trace events and safe error summaries go to stderr.

## Scope

- The CLI uses deterministic local model substitutes. The generation substitute answers the bundled serial-port and baud-rate patterns and abstains on other questions. The demo and Recall@K exercise the pipeline and its citation contract.
- Use an authorized local corpus directory whose contents are stable during ingestion. The scanner rejects links and special files. PDFs are decoded in a separate worker with a memory limit and a deadline.
- Each command builds a fresh in-memory index. CLI runs, evaluation and tests make no external model calls. Dependency installation can use PyPI before offline execution.

See the [architecture](docs/architecture/hld.md), [detailed design](docs/design/v0.1-lld.md), [RTM](docs/design/v0.1-rtm.md) and [roadmap](docs/architecture/roadmap.md).
