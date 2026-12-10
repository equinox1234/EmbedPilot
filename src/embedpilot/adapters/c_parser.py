"""Extract C function definitions from authorized source bytes."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import PurePosixPath

from tree_sitter import Language, Node, Parser
import tree_sitter_c

from embedpilot.domain import DocumentSource
from embedpilot.errors import RagError


C_SUFFIXES = frozenset({".c", ".h"})
MAX_C_SOURCE_BYTES = 512 * 1024
_C = Language(tree_sitter_c.language())
_DECLARATORS = {
    "identifier", "function_declarator", "pointer_declarator",
    "parenthesized_declarator", "attributed_declarator", "array_declarator",
}


@dataclass(frozen=True)
class FunctionSlice:
    name: str
    path: str
    start_line: int
    end_line: int
    start_byte: int
    end_byte: int
    text: str


@dataclass(frozen=True)
class CDefinitionSite:
    name: str
    path: str
    start_line: int
    is_static: bool


@dataclass(frozen=True)
class CCallSite:
    caller: CDefinitionSite
    expression: str
    direct_name: str | None
    line: int


def _name_node(declarator: Node | None) -> Node | None:
    while declarator is not None:
        if declarator.type == "identifier":
            return declarator
        nested = declarator.child_by_field_name("declarator")
        if nested is None and declarator.type in {"parenthesized_declarator", "attributed_declarator"}:
            nested = next((child for child in declarator.named_children if child.type in _DECLARATORS), None)
        declarator = nested
    return None


def _definitions(source: DocumentSource) -> Iterator[tuple[Node, CDefinitionSite]]:
    if PurePosixPath(source.relative_path).suffix.lower() not in C_SUFFIXES:
        raise RagError("unsupported_c_source", 2)
    if len(source.content) > MAX_C_SOURCE_BYTES:
        raise RagError("c_source_byte_limit", 3)
    try:
        source.content.decode("utf-8")
    except UnicodeDecodeError:
        raise RagError("invalid_c_utf8", 3) from None

    root = Parser(_C).parse(source.content).root_node
    if root.has_error:
        raise RagError("invalid_c_syntax", 3)

    pending = [root]
    while pending:
        node = pending.pop()
        if node.type != "function_definition":
            pending.extend(reversed(node.named_children))
            continue

        name = _name_node(node.child_by_field_name("declarator"))
        if name is None:
            raise RagError("unsupported_c_declarator", 3)
        yield node, CDefinitionSite(
            name=source.content[name.start_byte:name.end_byte].decode("utf-8"),
            path=source.relative_path,
            start_line=node.start_point.row + 1,
            is_static=any(
                child.type == "storage_class_specifier"
                and source.content[child.start_byte:child.end_byte] == b"static"
                for child in node.named_children
            ),
        )


class CFunctionParser:
    def extract(self, source: DocumentSource) -> tuple[FunctionSlice, ...]:
        return tuple(
            FunctionSlice(
                name=site.name,
                path=site.path,
                start_line=site.start_line,
                end_line=node.end_point.row + int(node.end_point.column > 0),
                start_byte=node.start_byte,
                end_byte=node.end_byte,
                text=source.content[node.start_byte:node.end_byte].decode("utf-8"),
            )
            for node, site in _definitions(source)
        )

    def analyze_calls(
        self, source: DocumentSource
    ) -> tuple[tuple[CDefinitionSite, ...], tuple[CCallSite, ...]]:
        definitions = []
        calls = []
        for node, site in _definitions(source):
            definitions.append(site)
            body = node.child_by_field_name("body")
            if body is not None:
                calls.extend(_call_sites(body, site, source.content))
        return tuple(definitions), tuple(calls)


def _call_sites(body: Node, caller: CDefinitionSite, content: bytes) -> Iterator[CCallSite]:
    pending = [body]
    while pending:
        node = pending.pop()
        if node.type in {"function_definition", "preproc_include", "preproc_call", "preproc_function_def"}:
            continue
        if node.type == "call_expression":
            callee = node.child_by_field_name("function")
            if callee is not None:
                expression = content[callee.start_byte:callee.end_byte].decode("utf-8")
                yield CCallSite(
                    caller,
                    expression,
                    expression if callee.type == "identifier" else None,
                    node.start_point.row + 1,
                )
        condition = node.child_by_field_name("condition") if node.type.startswith("preproc_") else None
        pending.extend(child for child in reversed(node.named_children) if child != condition)
