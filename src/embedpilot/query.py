"""Retrieve local evidence and validate references returned by a model adapter."""

from embedpilot.adapters.vector_store import FaissVectorStore, IndexSnapshot
from embedpilot.config import Budget, Settings
from embedpilot.domain import AnswerResult, Citation, GenerationResult, Hit
from embedpilot.errors import RagError
from embedpilot.ports import EmbeddingProvider, LLMProvider
from embedpilot.tracing import Tracer


INSUFFICIENT = "证据不足，无法从当前资料回答。"


def validate_question(question: str, settings: Settings) -> None:
    if not question.strip() or len(question.encode("utf-8")) > 1024:
        raise RagError("invalid_question", 2)
    if len(question.encode("utf-8")) + settings.output_bytes >= settings.prompt_bytes:
        raise RagError("question_budget", 2)


def retrieve(
    question: str,
    snapshot: IndexSnapshot,
    provider: EmbeddingProvider,
    store: FaissVectorStore,
    k: int,
    budget: Budget,
    tracer: Tracer,
) -> tuple[Hit, ...]:
    validate_question(question, budget.settings)
    budget.settings.check_top_k(k)
    with tracer.span("retrieve"):
        with tracer.span("embed_query"):
            vector = provider.embed_query(question, timeout=budget.call_timeout())
        budget.remaining()
        return store.search(snapshot, vector, provider.profile, k)


def answer_question(
    question: str,
    snapshot: IndexSnapshot,
    provider: EmbeddingProvider,
    llm: LLMProvider,
    store: FaissVectorStore,
    k: int,
    budget: Budget,
    tracer: Tracer,
) -> AnswerResult:
    hits = retrieve(question, snapshot, provider, store, k, budget, tracer)
    settings = budget.settings
    # UTF-8 bytes are a conservative accounting unit for the offline adapter.
    remaining = settings.prompt_bytes - settings.output_bytes - len(question.encode("utf-8")) - 256
    selected = []
    for hit in hits:
        size = len(hit.chunk.text.encode("utf-8")) + len(hit.chunk.chunk_id)
        if size <= remaining:
            selected.append(hit)
            remaining -= size

    def insufficient() -> AnswerResult:
        return AnswerResult("insufficient_evidence", INSUFFICIENT, (), tracer.trace_id)

    if not selected:
        return insufficient()
    with tracer.span("generate"):
        result = llm.generate(
            question, tuple(selected), output_limit=settings.output_bytes, timeout=budget.call_timeout()
        )
        budget.remaining()

    with tracer.span("validate"):
        if not isinstance(result, GenerationResult) or not isinstance(result.evidence_ids, tuple):
            raise RagError("invalid_generation_result", 4)
        if not all(isinstance(chunk_id, str) for chunk_id in result.evidence_ids):
            raise RagError("invalid_generation_result", 4)
        if result.answer is None and not result.evidence_ids:
            return insufficient()
        allowed = {hit.chunk.chunk_id: hit.chunk for hit in selected}
        if (
            not isinstance(result.answer, str)
            or not result.answer.strip()
            or len(result.answer.encode("utf-8")) > settings.output_bytes
            or not result.evidence_ids
            or len(set(result.evidence_ids)) != len(result.evidence_ids)
            or any(chunk_id not in allowed for chunk_id in result.evidence_ids)
        ):
            raise RagError("invalid_generation_result", 4)
        citations = tuple(
            Citation(chunk_id, allowed[chunk_id].source, allowed[chunk_id].text)
            for chunk_id in result.evidence_ids
        )
        return AnswerResult("answered", result.answer, citations, tracer.trace_id)
