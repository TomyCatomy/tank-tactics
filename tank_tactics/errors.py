"""The error the service raises for anything a client did wrong (the API turns it into
``{"error": {"code", "message"}}`` with ``status``)."""
from __future__ import annotations


class ServiceError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
