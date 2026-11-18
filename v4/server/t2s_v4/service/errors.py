"""Misuse of an operation: raised by the service, returned by every transport as {error: {code, message, valid_values?}}."""
from __future__ import annotations

from ..contract import ApiError, ErrorPayload


class ServiceError(Exception):
    def __init__(self, code: str, message: str, valid_values: list[str] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.valid_values = valid_values

    def payload(self) -> ErrorPayload:
        return ErrorPayload(error=ApiError(code=self.code, message=self.message, valid_values=self.valid_values))
