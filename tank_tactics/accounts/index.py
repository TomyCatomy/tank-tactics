"""Which account owns each seat, kept in memory so that checking it on every request
costs no trip to the database (production's is a region away).

Loaded at boot from the store, then changed only by the service, under the game's
lock and after the database has the change.
"""
from __future__ import annotations

import threading
from collections import defaultdict

from ..store import Owner

SeatKey = tuple[str, str]  # (game id, player id)


class SeatIndex:
    def __init__(self, owners: dict[SeatKey, Owner | None]):
        self._owners: dict[SeatKey, Owner | None] = {}
        self._held: dict[str, set[SeatKey]] = defaultdict(set)  # user id -> their seats
        self._lock = threading.Lock()
        for seat, owner in owners.items():
            self._put(seat, owner)

    def _put(self, seat: SeatKey, owner: Owner | None) -> None:
        old = self._owners.get(seat)
        if old is not None:
            self._held[old.user_id].discard(seat)
            if not self._held[old.user_id]:
                del self._held[old.user_id]
        self._owners[seat] = owner
        if owner is not None:
            self._held[owner.user_id].add(seat)

    def known(self, game_id: str, player_id: str) -> bool:
        return (game_id, player_id) in self._owners

    def owner(self, game_id: str, player_id: str) -> Owner | None:
        """The seat's owner; None for an unknown seat, or one no account has claimed yet."""
        return self._owners.get((game_id, player_id))

    def set(self, game_id: str, player_id: str, owner: Owner | None) -> None:
        with self._lock:
            self._put((game_id, player_id), owner)

    def drop(self, game_id: str, player_id: str) -> None:
        """Forget a seat that is gone (its player left the lobby)."""
        with self._lock:
            self._put((game_id, player_id), None)
            del self._owners[(game_id, player_id)]

    def replace_game(self, game_id: str, owners: dict[SeatKey, Owner | None]) -> None:
        """Swap in what the database has for one game."""
        with self._lock:
            for seat in [s for s in self._owners if s[0] == game_id]:
                self._put(seat, None)
                del self._owners[seat]
            for seat, owner in owners.items():
                self._put(seat, owner)

    def seats_of(self, user_id: str, game_id: str | None = None) -> list[SeatKey]:
        """The seats this account holds, in every game or just ``game_id``."""
        with self._lock:
            return sorted(s for s in self._held.get(user_id, ()) if game_id is None or s[0] == game_id)
