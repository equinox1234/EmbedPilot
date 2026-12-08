from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
import sys

from pypdf import PdfReader, PdfWriter
import pytest

from embedpilot.adapters.document_parser import LocalDocumentParser
from embedpilot.domain import DocumentSource
from embedpilot.errors import DocumentParseError


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "document-rag"


def test_markdown_preserves_text_and_relative_source():
    data = (FIXTURES / "markdown" / "modbus-demo.md").read_bytes()
    parser = LocalDocumentParser()
    document = parser.parse(DocumentSource("manuals/modbus-demo.md", data))

    assert document.source_path == "manuals/modbus-demo.md"
    assert document.content_sha256 == sha256(data).hexdigest()
    assert len(document.segments) == 1
    segment = document.segments[0]
    assert segment.page is None
    assert segment.text == data.decode("utf-8")
    offset = segment.text.index("9600")
    assert segment.text[offset:offset + 4] == "9600"
    assert parser.parse(DocumentSource("manuals/./modbus-demo.md", data)) == document
    assert parser.parse(DocumentSource("other/modbus-demo.md", data)).document_id != document.document_id


def test_txt_accepts_utf8_with_bom():
    document = LocalDocumentParser().parse(DocumentSource("manual.TXT", "说明".encode("utf-8-sig")))
    assert document.segments[0].text == "说明"


def test_pdf_preserves_page_numbers_and_searchable_text():
    content = (FIXTURES / "pdf" / "modbus-demo.pdf").read_bytes()
    document = LocalDocumentParser().parse(DocumentSource("modbus-demo.pdf", content))

    assert document.source_path == "modbus-demo.pdf"
    assert [segment.page for segment in document.segments] == [1, 2]
    assert "9600" not in document.segments[0].text
    assert "9600" in document.segments[1].text


def test_pdf_skips_blank_page_without_renumbering():
    original = PdfReader(FIXTURES / "pdf" / "modbus-demo.pdf")
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.add_page(original.pages[1])
    data = BytesIO()
    writer.write(data)

    document = LocalDocumentParser().parse(DocumentSource("manual.pdf", data.getvalue()))
    assert [segment.page for segment in document.segments] == [2]
    assert "9600" in document.segments[0].text


def test_image_only_or_blank_pdf_returns_no_text():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    data = BytesIO()
    writer.write(data)

    with pytest.raises(DocumentParseError) as error:
        LocalDocumentParser().parse(DocumentSource("blank.pdf", data.getvalue()))
    assert error.value.code == "empty_text"


@pytest.mark.parametrize(
    ("name", "data", "code"),
    [
        ("../example.md", b"text", "invalid_source_path"),
        ("C:/example.md", b"text", "invalid_source_path"),
        ("example.html", b"text", "unsupported_format"),
        ("example.txt", bytes([255]), "invalid_utf8"),
        ("example.md", b"  ", "empty_text"),
        ("example.pdf", b"broken PDF", "invalid_pdf"),
    ],
)
def test_bad_input_returns_a_typed_error(name, data, code):
    with pytest.raises(DocumentParseError) as error:
        LocalDocumentParser().parse(DocumentSource(name, data))
    assert error.value.code == code


@pytest.mark.parametrize(
    ("limits", "code"),
    [
        ({"max_file_bytes": 1}, "file_too_large"),
        ({"max_pdf_pages": 1}, "pdf_page_limit"),
        ({"max_pdf_text_chars": 1}, "pdf_text_limit"),
    ],
)
def test_pdf_limits(limits, code):
    data = (FIXTURES / "pdf" / "modbus-demo.pdf").read_bytes()
    with pytest.raises(DocumentParseError) as error:
        LocalDocumentParser(**limits).parse(DocumentSource("manual.pdf", data))
    assert error.value.code == code


def test_pdf_timeout_kills_and_reaps_worker(monkeypatch):
    original_run = subprocess.run
    original_popen = subprocess.Popen
    workers = []

    def record_worker(*args, **kwargs):
        worker = original_popen(*args, **kwargs)
        workers.append(worker)
        return worker

    def run_sleeping_worker(_command, **kwargs):
        return original_run([sys.executable, "-I", "-c", "import time; time.sleep(30)"], **kwargs)

    monkeypatch.setattr(subprocess, "Popen", record_worker)
    monkeypatch.setattr(subprocess, "run", run_sleeping_worker)
    with pytest.raises(DocumentParseError) as error:
        LocalDocumentParser(pdf_timeout=0.2).parse(DocumentSource("manual.pdf", b"test"))

    assert error.value.code == "pdf_timeout"
    assert len(workers) == 1
    assert workers[0].poll() is not None
