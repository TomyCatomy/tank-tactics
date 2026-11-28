"""Recovering from a game write that failed with its outcome unknown.

The database commits before memory changes, so after a failed write (a connection
lost during the commit, even after the store's retry) it may be ahead. Such a game
is read back before its next change, which would otherwise build on stale state.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Callable, Iterator


class Unsure:
    """The games to read back from the database before changing them again."""

    def __init__(self, reload: Callable[[str], None]):
        self._reload = reload
        self._games: set[str] = set()

    @contextmanager
    def writing(self, game_id: str) -> Iterator[None]:
        """Around a database write for this game."""
        try:
            yield
        except Exception:
            self._games.add(game_id)
            raise

    def settle(self, game_id: str) -> None:
        """Read the game back if needed. Call under its lock, before reading its state."""
        if game_id in self._games:
            self._reload(game_id)  # if this fails too, the game stays unsure
            self._games.discard(game_id)
