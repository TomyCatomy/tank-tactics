"""Telling a dropped database connection from other errors."""
from __future__ import annotations

from typing import Any

from sqlalchemy.exc import DBAPIError


class ConnectionDropped(Exception):
    """The operation's connection was lost; whether its writes happened is unknown."""


def is_dropped(driver: Any, error: BaseException) -> bool:
    """Whether ``error``, raised while using the connection ``driver``, came from losing
    it. (Failing to connect at all is not retried, as connecting already waits.)"""
    if isinstance(error, DBAPIError):
        if error.connection_invalidated:
            return True
        error = error.orig or error
    # psycopg errors, from SQLAlchemy or straight out of a pipeline. SQLite never matches.
    if getattr(driver, "closed", False) or getattr(driver, "broken", False):
        return True
    state = getattr(error, "sqlstate", None) or ""
    return state.startswith(("08", "57P"))  # connection errors; the server shutting down
