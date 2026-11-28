"""A short-lived cache of checked sign-in sessions, so a signed-in player's requests
don't each ask the database who they are.

The server is the only writer of sessions and drops the cache whenever it changes
one, so an entry can only be out of date if the database was edited by hand, and
then for at most ``TTL`` seconds.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Callable

from .store import User

TTL = 60.0
SIZE = 1024


class SessionCache:
    def __init__(self, load: Callable[[str, float], tuple[User, float] | None], clock: Callable[[], float]):
        """``load(token_hash, now)`` returns a live session's user and expiry time."""
        self._load, self._clock = load, clock
        self._entries: OrderedDict[str, tuple[User, float]] = OrderedDict()  # hash -> (user, good until)
        self._changes = 0
        self._lock = threading.Lock()

    def user(self, token_hash: str) -> User | None:
        now = self._clock()
        with self._lock:
            hit = self._entries.get(token_hash)
            if hit is not None and now < hit[1]:
                return hit[0]
            changes = self._changes
        found = self._load(token_hash, now)
        if found is None:
            return None
        user, expires_at = found
        with self._lock:
            # Not if a session changed while we were reading: what we read may predate it.
            if changes == self._changes:
                self._entries[token_hash] = (user, min(expires_at, now + TTL))
                self._entries.move_to_end(token_hash)
                while len(self._entries) > SIZE:
                    self._entries.popitem(last=False)
        return user

    def clear(self) -> None:
        """Call after changing any session or user."""
        with self._lock:
            self._changes += 1
            self._entries.clear()
