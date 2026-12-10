# EmbedPilot

EmbedPilot V0.2 adds offline C Code RAG alongside the Document RAG command-line tool for UTF-8 TXT, Markdown and text-layer PDFs. It retrieves evidence with FAISS, returns source citations and emits JSON trace events.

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

## V0.2: C function locations

```sh
uv sync --locked
uv run --locked embedpilot symbols --corpus tests/fixtures/code-rag
```

The source-only corpus accepts UTF-8 `.c` and `.h` files. Each result includes a function name, a relative path, inclusive line numbers, half-open byte offsets and the original function text. Tree-sitter inspects syntax without compiling or running C code. Preprocessor conditions are not evaluated. This command is the first Code RAG step and extracts function definitions.

Search the same C functions by keywords:

```sh
uv run --locked embedpilot code-search --corpus tests/fixtures/code-rag --query "默认波特率在哪里设置？" --top-k 2
```

This offline keyword baseline gives each distinct matched name term three points and each additional matched source term one point. Equal scores use relative path and byte offset. The sample recognizes the Chinese aliases for default, baud rate and serial port. Results include matching terms and the original source location.

Run the same query with `--mode vector` to compare against FAISS exact cosine search:

```sh
uv run --locked embedpilot code-search --corpus tests/fixtures/code-rag --query "默认波特率在哪里设置？" --mode vector --top-k 2
```

This mode reuses the offline lexical-hash embedding. Its cosine scores are on a different scale from keyword points. For this fixture, keyword ties put the function at line 4 first, while vector scoring puts the wrapper at line 8 first. Both modes return the source location for each hit.

### Compare code retrieval with labeled queries

```sh
uv run --locked embedpilot code-eval --corpus tests/fixtures/code-rag --dataset tests/fixtures/code-evaluation.json
```

The default is Top-1. A query counts as a hit when a result in the first K matches a labeled function by relative path, name and starting line. On this three-query fixture, keyword, vector and hybrid each get 2/3 at K=1 and 3/3 at K=2. Keyword and vector miss different queries. These results measure the bundled fixture.

Use `--mode hybrid` with `code-search` to combine keyword and vector rankings. Reciprocal rank fusion adds `1 / (60 + rank)` for each list that contains a function. It considers up to 10 candidates per retriever by default, or Top-K when K is larger. Equal fused scores use source path and byte offset. On this small fixture, opposite rankings tie after fusion, so the source-order tie break leaves the Top-1 hit count unchanged. [RRF paper](https://doi.org/10.1145/1571941.1572114)

Use `--mode rerank` with `code-search` to rescore the first three hybrid candidates before returning Top-K. When K exceeds three, the window grows to K. Exact function names receive priority, rarer matching terms in the candidate sources receive more weight, and ties keep the hybrid order. The multi-file fixture measures gains and regressions in [the retrieval evidence](docs/reviews/evidence/v0.2-multifile-retrieval.md).

### Inspect C call sites

```sh
uv run --locked embedpilot code-calls --corpus tests/fixtures/code-rag --function default_baud_rate
```

The demo reports a call at `serial_config.c:9` with a candidate definition at line 4. A call can have a candidate, multiple ambiguous candidates, an unresolved name, or an indirect target expression. Candidate matching is syntactic. Macro expansion, local variable shadowing and function-pointer binding require further analysis.

### Save and reuse a code index

```powershell
embedpilot code-index --corpus tests/fixtures/code-rag --output code-index.json
embedpilot code-search --corpus tests/fixtures/code-rag --query "9600" --mode vector --index code-index.json
```

Keep the JSON outside the corpus. Builds refuse to overwrite an existing path. The second command scans code to check the function snapshot and builds the in-memory FAISS index from the saved vectors, skipping function embedding. A stale index requires rebuilding to a new output path. Vector, hybrid and rerank modes accept the saved index. The JSON is a local cache and should stay outside version control.

Code search trace events record mode, Top-K, opaque candidate IDs, rank, score and duration on stderr. Source text and queries are excluded from trace events. See the [V0.2 requirements and acceptance record](docs/reviews/evidence/v0.2-offline-acceptance.md).
