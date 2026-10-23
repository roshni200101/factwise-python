class AppError(Exception):
    """Base class for every error raised intentionally by the APIs."""

class ValidationError(AppError):
    """Input is malformed or violates a constraint."""

class NotFoundError(AppError):
    """Referenced entity does not exist."""

class ConflictError(AppError):
    """Valid request but conflicts with state (duplicates, closed board...)."""