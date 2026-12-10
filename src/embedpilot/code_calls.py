"""Report syntactic C call sites with tentative same-name target definitions."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from embedpilot.adapters.c_parser import (
    C_SUFFIXES,
    MAX_C_SOURCE_BYTES,
    CCallSite,
    CDefinitionSite,
    CFunctionParser,
)
from embedpilot.config import Budget
from embedpilot.corpus import read_corpus
from embedpilot.errors import RagError
from embedpilot.tracing import Tracer


_MAX_CALLS = 2048


@dataclass(frozen=True)
class CallRelation:
    caller: str
    callee: str
    path: str
    line: int
    status: str
    candidates: tuple[CDefinitionSite, ...]


def find_code_calls(
    corpus: Path, caller: str | None, budget: Budget, tracer: Tracer
) -> tuple[CallRelation, ...]:
    parser = CFunctionParser()
    by_name: dict[str, list[CDefinitionSite]] = defaultdict(list)
    calls: list[CCallSite] = []
    total_definitions = 0
    with tracer.span("scan_c_calls"):
        for source in read_corpus(
            corpus, budget.settings, budget, MAX_C_SOURCE_BYTES, suffixes=C_SUFFIXES
        ):
            with tracer.span("parse_c_calls"):
                definitions, sites = parser.analyze_calls(source)
                total_definitions += len(definitions)
                if total_definitions > budget.settings.max_chunks:
                    raise RagError("c_function_budget", 3)
                if len(calls) + len(sites) > _MAX_CALLS:
                    raise RagError("c_call_budget", 3)
                for definition in definitions:
                    by_name[definition.name].append(definition)
                calls.extend(sites)

    if caller is not None and caller not in by_name:
        raise RagError("unknown_c_caller", 2)

    with tracer.span("match_c_call_names"):
        relations = []
        for site in calls:
            budget.remaining()
            if caller is not None and site.caller.name != caller:
                continue
            if site.direct_name is None:
                matches, status = (), "indirect"
            else:
                matches = tuple(
                    definition for definition in by_name.get(site.direct_name, ())
                    if not definition.is_static or definition.path == site.caller.path
                )
                status = "ambiguous" if len(matches) > 1 else "candidate" if matches else "unresolved"
            relations.append(CallRelation(
                site.caller.name, site.expression, site.caller.path, site.line, status, matches
            ))
        return tuple(relations)
