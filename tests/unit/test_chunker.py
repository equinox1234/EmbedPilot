from dataclasses import replace
from pathlib import Path

import pytest

from embedpilot.adapters.chunker import ChunkSettings, RecursiveCharacterChunker
from embedpilot.adapters.document_parser import LocalDocumentParser
from embedpilot.domain import DocumentSource


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "document-rag"


def parse_markdown(text):
    return LocalDocumentParser().parse(DocumentSource("demo.md", text.encode("utf-8")))


def test_paragraph_boundary_takes_precedence_over_a_later_line_break():
    document = parse_markdown("第一段。\r\n\r\n第二段。\r\n第三行。\r\n第四行。")
    chunks = RecursiveCharacterChunker().split(document, ChunkSettings(size=17, overlap=0))

    assert chunks[0].text == "第一段。"
    assert chunks[1].text.startswith("第二段。")


@pytest.mark.parametrize(
    ("text", "size", "expected"),
    [
        ("first\nsecond. Third.", 15, "first"),
        ("甲乙。丙丁戊己庚辛", 6, "甲乙。"),
        ("abcdefghi", 4, "abcd"),
    ],
)
def test_boundary_falls_back_to_line_sentence_or_character(text, size, expected):
    chunks = RecursiveCharacterChunker().split(
        parse_markdown(text), ChunkSettings(size=size, overlap=0)
    )
    assert chunks[0].text == expected


def test_unicode_overlap_and_trim_keep_exact_offsets():
    text = "  甲乙🙂丙丁戊己   "
    settings = ChunkSettings(size=6, overlap=2)
    chunks = RecursiveCharacterChunker().split(parse_markdown(text), settings)
    assert [(chunk.start, chunk.end) for chunk in chunks] == [(2, 6), (4, 9)]
    assert all(chunk.text == text[chunk.start:chunk.end] for chunk in chunks)
    assert chunks[0].text[-2:] == chunks[1].text[:2]


def test_whitespace_tail_does_not_duplicate_a_chunk():
    chunks = RecursiveCharacterChunker().split(
        parse_markdown("abc" + " " * 30 + "z"), ChunkSettings(size=5, overlap=4)
    )
    assert [chunk.text for chunk in chunks] == ["abc", "z"]


def test_ids_repeat_and_include_parser_version_and_split_settings():
    document = parse_markdown("same text")
    chunker = RecursiveCharacterChunker()
    settings = ChunkSettings(size=20, overlap=0)
    original = chunker.split(document, settings)

    assert original == chunker.split(parse_markdown("same text"), settings)
    assert original[0].chunk_id != chunker.split(document, ChunkSettings(21, 0))[0].chunk_id
    assert original[0].chunk_id != chunker.split(
        replace(document, parser_version="utf8-v2"), settings
    )[0].chunk_id


def test_pdf_chunks_reference_only_their_own_page():
    path = FIXTURES / "pdf" / "modbus-demo.pdf"
    document = LocalDocumentParser().parse(DocumentSource(path.name, path.read_bytes()))
    segments = {segment.segment_id: segment for segment in document.segments}
    settings = ChunkSettings(size=48, overlap=12)
    chunks = RecursiveCharacterChunker().split(document, settings)

    assert {chunk.source.page for chunk in chunks} == {1, 2}
    assert {chunk.source.page for chunk in chunks if "9600" in chunk.text} == {2}
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
    for chunk in chunks:
        segment = segments[chunk.segment_id]
        assert chunk.source.source_path == "modbus-demo.pdf"
        assert chunk.source.content_sha256 == document.content_sha256
        assert chunk.source.page == segment.page
        assert 0 <= chunk.start < chunk.end <= len(segment.text)
        assert len(chunk.text) <= settings.size
        assert chunk.text == segment.text[chunk.start:chunk.end]


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (5, -1), (5, 5)])
def test_invalid_chunk_settings(size, overlap):
    with pytest.raises(ValueError, match="overlap"):
        ChunkSettings(size=size, overlap=overlap)
