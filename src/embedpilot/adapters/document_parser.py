"""Parse authorized in-memory snapshots and preserve their provenance."""

from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version
import json
from math import isfinite
import os
from pathlib import PurePosixPath, PureWindowsPath
import subprocess
import sys

from embedpilot.domain import Document, DocumentSource, Segment
from embedpilot.errors import DocumentParseError


@dataclass(frozen=True)
class LocalDocumentParser:
    max_file_bytes: int = 10 * 1024 * 1024
    max_pdf_pages: int = 100
    pdf_timeout: float = 10.0
    max_pdf_text_chars: int = 1_000_000

    def __post_init__(self) -> None:
        if min(self.max_file_bytes, self.max_pdf_pages, self.max_pdf_text_chars) < 1:
            raise ValueError("Parser limits must be positive")
        if not isfinite(self.pdf_timeout) or self.pdf_timeout <= 0:
            raise ValueError("PDF timeout must be positive and finite")

    def parse(self, source: DocumentSource) -> Document:
        name = source.relative_path
        path = PurePosixPath(name)
        if (
            not path.parts
            or path.is_absolute()
            or ".." in path.parts
            or PureWindowsPath(name).drive
            or "\0" in name
            or "\\" in name
        ):
            raise DocumentParseError("invalid_source_path")
        if len(source.content) > self.max_file_bytes:
            raise DocumentParseError("file_too_large")

        suffix = path.suffix.lower()
        if suffix in {".txt", ".md"}:
            parser_version = "utf8-v1"
            try:
                texts = [(None, source.content.decode("utf-8-sig"))]
            except UnicodeDecodeError:
                raise DocumentParseError("invalid_utf8") from None
        elif suffix == ".pdf":
            parser_version = f"pypdf-{version('pypdf')}-v1"
            texts = self._parse_pdf(source.content)
        else:
            raise DocumentParseError("unsupported_format")

        relative_path = path.as_posix()
        content_sha256 = sha256(source.content).hexdigest()
        document_id = sha256(f"{relative_path}\0{content_sha256}".encode()).hexdigest()
        segments = tuple(
            Segment(f"{document_id}:{page if page is not None else 'text'}", text, page)
            for page, text in texts
            if text.strip()
        )
        if not segments:
            raise DocumentParseError("empty_text")
        return Document(document_id, relative_path, content_sha256, parser_version, segments)

    def _parse_pdf(self, content: bytes) -> list[tuple[int, str]]:
        # Pass the snapshot on stdin so the worker never needs its source path.
        env = {
            key: value
            for key, value in os.environ.items()
            if key.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR"}
        }
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-m",
                    "embedpilot.adapters._pdf_worker",
                    str(self.max_pdf_pages),
                    str(self.max_pdf_text_chars),
                ],
                input=content,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=env,
                timeout=self.pdf_timeout,
                check=True,
            )
            data = json.loads(result.stdout)
        except subprocess.TimeoutExpired:
            raise DocumentParseError("pdf_timeout") from None
        except (subprocess.CalledProcessError, OSError, ValueError):
            raise DocumentParseError("pdf_worker_failed") from None

        if "error" in data:
            raise DocumentParseError(data["error"])
        return [(page, text) for page, text in data["pages"]]
