"""Decode a PDF in a separate, terminable process."""

from io import BytesIO
import json
import sys

from embedpilot.adapters._pdf_limits import limit_pdf_memory


def extract_pdf(
    content: bytes, max_pages: int, max_text_chars: int
) -> dict[str, str | list[tuple[int, str]]]:
    try:
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(content), strict=True)
        if reader.is_encrypted:
            return {"error": "encrypted_pdf"}
        if len(reader.pages) > max_pages:
            return {"error": "pdf_page_limit"}

        pages = []
        text_length = 0
        for number, page in enumerate(reader.pages, start=1):
            text = page.extract_text()
            text_length += len(text)
            if text_length > max_text_chars:
                return {"error": "pdf_text_limit"}
            if text.strip():
                pages.append((number, text))
    except MemoryError:
        return {"error": "pdf_memory_limit"}
    except Exception:
        # Keep parser diagnostics and source contents in the worker.
        return {"error": "invalid_pdf"}

    return {"pages": pages}


if __name__ == "__main__":
    try:
        limit_pdf_memory()
    except (OSError, ValueError):
        result = {"error": "pdf_memory_guard_unavailable"}
    else:
        result = extract_pdf(sys.stdin.buffer.read(), int(sys.argv[1]), int(sys.argv[2]))
    print(json.dumps(result, ensure_ascii=True))
