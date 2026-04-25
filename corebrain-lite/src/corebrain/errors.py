from __future__ import annotations

class CoreBrainError(Exception):
    pass


class NotFoundError(CoreBrainError):
    pass


class ValidationError(CoreBrainError):
    pass


class ConflictError(CoreBrainError):
    pass
