"""Errors safe to report without including document contents."""


class DocumentParseError(ValueError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class RagError(Exception):
    """A stable application error carrying no user data."""

    def __init__(self, code: str, exit_code: int) -> None:
        self.code = code
        self.exit_code = exit_code
        super().__init__(code)
