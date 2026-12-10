class RewindError(Exception):
    """Base class for expected Rewind errors."""


class CollectorFailure(RewindError):
    """Raised by a collector for a known failure; carries a short code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class SchemaTooNewError(RewindError):
    """The database was written by a newer Rewind."""


class NotFoundError(RewindError):
    pass
