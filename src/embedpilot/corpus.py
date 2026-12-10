"""Read bounded snapshots from an explicitly authorized, stable local corpus."""

from collections.abc import Iterator
import os
from pathlib import Path
import stat

from embedpilot.config import Budget, Settings
from embedpilot.domain import DocumentSource
from embedpilot.errors import RagError


_SUPPORTED = frozenset({".md", ".txt", ".pdf"})


def _check_path(path: Path) -> os.stat_result:
    item = path.lstat()
    if stat.S_ISLNK(item.st_mode) or (
        getattr(item, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise RagError("corpus_link_denied", 2)
    return item


def _fingerprint(item: os.stat_result) -> tuple[int, ...]:
    return item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns


def read_snapshot(path: Path, maximum: int) -> bytes:
    before = _check_path(path)
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise RagError("corpus_file_denied", 2)
    if before.st_size > maximum:
        raise RagError("corpus_byte_limit", 3)

    flags = os.O_RDONLY
    for flag in ("O_BINARY", "O_NOFOLLOW", "O_NONBLOCK"):
        flags |= getattr(os, flag, 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        opened = os.fstat(handle.fileno())
        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
            raise RagError("corpus_file_denied", 2)
        if _fingerprint(opened)[:4] != _fingerprint(before)[:4]:
            raise RagError("corpus_changed", 2)
        data = handle.read(maximum + 1)
        after = os.fstat(handle.fileno())

    if len(data) > maximum:
        raise RagError("corpus_byte_limit", 3)
    if (
        len(data) != before.st_size
        or _fingerprint(after) != _fingerprint(opened)
        or _fingerprint(_check_path(path)) != _fingerprint(before)
    ):
        raise RagError("corpus_changed", 2)
    return data


def read_corpus(
    root: Path,
    settings: Settings,
    budget: Budget,
    max_file_bytes: int,
    *,
    suffixes: frozenset[str] = _SUPPORTED,
) -> Iterator[DocumentSource]:
    try:
        root = Path(os.path.abspath(root))
        if root.drive.startswith(chr(92) * 2):
            raise RagError("local_corpus_required", 2)
        for parent in reversed(root.parents):
            _check_path(parent)
        if not stat.S_ISDIR(_check_path(root).st_mode):
            raise RagError("invalid_corpus_root", 2)

        pending = [root]
        files = []
        entries = 0
        while pending:
            budget.remaining()
            directory = pending.pop()
            if not stat.S_ISDIR(_check_path(directory).st_mode):
                raise RagError("corpus_changed", 2)
            with os.scandir(directory) as children:
                for entry in children:
                    entries += 1
                    if entries > settings.max_entries:
                        raise RagError("corpus_entry_limit", 3)
                    path = Path(entry.path)
                    info = _check_path(path)
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(path)
                    elif stat.S_ISREG(info.st_mode) and path.suffix.lower() in suffixes:
                        files.append(path)
                        if len(files) > settings.max_files:
                            raise RagError("corpus_file_limit", 3)
                    else:
                        raise RagError("unsupported_corpus_entry", 3)

        if not files:
            raise RagError("empty_corpus", 3)
        total = 0
        for path in sorted(files, key=lambda path: path.relative_to(root).as_posix()):
            budget.remaining()
            for parent in path.parents:
                _check_path(parent)
                if parent == root:
                    break
            content = read_snapshot(path, min(max_file_bytes, settings.max_total_bytes - total))
            total += len(content)
            yield DocumentSource(path.relative_to(root).as_posix(), content)
    except OSError:
        raise RagError("corpus_access_error", 2) from None
