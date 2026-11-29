"""Linking seats to accounts, for the game service: merging a device account's seats
into a Google account, claiming seats no account has yet, reporting whose seats a
device's tokens open, and issuing or replacing seat tokens.
"""
from __future__ import annotations

import secrets
from contextlib import ExitStack
from typing import TYPE_CHECKING, Any, Sequence

from .. import game
from ..config import is_storable_text
from ..errors import ServiceError
from ..store import Owner, User, hash_token

if TYPE_CHECKING:
    from ..service import GameService


class LinkingMixin:
    def merge_seats(self: GameService, device_id: str, user_id: str) -> int:
        """Move a device account's seats to a Google account (on signing in there), but
        never a second seat in a game: that one stays with the device account."""
        games = sorted({gid for gid, _ in self.seat_index.seats_of(device_id)})
        moves: list[tuple[str, str, Owner]] = []
        with ExitStack() as stack:
            for gid in games:  # in order, so two merges can't each wait for the other
                stack.enter_context(self._locked(gid))
            for gid in games:
                seats = [pid for _, pid in self.seat_index.seats_of(device_id, gid)]
                if not seats or self.seat_index.seats_of(user_id, gid):
                    continue
                if len(seats) > 1:  # debug local seats: the first to join moves
                    state = self._game(gid)
                    seats.sort(key=lambda pid: [p.id for p in state.players].index(pid))
                moves.append((gid, seats[0], Owner(user_id, True)))
            self._set_owners(moves)
        return len(moves)

    def link_seats(self: GameService, user: User, tokens: list[str]) -> int:
        """Claim seats no account has yet (from before device accounts) that the client
        holds tokens for. A Google account skips games where it already has a seat.
        Returns how many seats were newly linked."""
        user_id = user.id
        with self._global:
            hits = [self.tokens.get(hash_token(t)) for t in dict.fromkeys(tokens) if is_storable_text(t)]
        free = {hit for hit in hits if hit is not None and self.seat_index.known(*hit)
                and self.seat_index.owner(*hit) is None}
        linked = 0
        for game_id, player_id in sorted(free):
            with self._locked(game_id):  # so a concurrent removal or claim can't race the link
                if self.seat_index.owner(game_id, player_id) is not None or not self.seat_index.known(game_id, player_id):
                    continue
                if user.google and self.seat_index.seats_of(user_id, game_id):
                    continue
                self._set_owners([(game_id, player_id, Owner(user_id, user.google))])
                linked += 1
        return linked

    def seat_owners(self: GameService, sessions: Sequence[Any], tokens: list[str]) -> list[str]:
        """Whose seat each token opens, from the caller's side: "yours" (one of the
        caller's accounts), "other" (another account), "free" (on no account yet) or
        "unknown" (not a live seat). A device keeps only the seats it may show."""
        ids = {u.id for u in self.session_users(sessions)}
        with self._global:
            hits = [self.tokens.get(hash_token(t)) if is_storable_text(t) else None for t in tokens]

        def status(hit: tuple[str, str] | None) -> str:
            if hit is None or not self.seat_index.known(*hit):
                return "unknown"
            owner = self.seat_index.owner(*hit)
            return "free" if owner is None else "yours" if owner.user_id in ids else "other"

        return [status(hit) for hit in hits]

    def claim_seat(self: GameService, game_id: str, user_id: str) -> dict[str, str]:
        """A fresh token for the account's seat in this game, so it can be played from
        another device. Earlier tokens for the seat keep working."""
        seats = self.seat_index.seats_of(user_id, game_id) if is_storable_text(game_id) else []
        if not seats:
            raise ServiceError("not_found", "You have no seat in this game.", 404)
        player_id = seats[0][1]
        token = secrets.token_urlsafe(24)
        th = hash_token(token)
        with self._locked(game_id):
            # Under the game lock, so a concurrent removal can't leave a dangling token.
            if game.find_player(self._game(game_id), player_id) is None:
                raise ServiceError("not_found", "You have no seat in this game.", 404)
            self.store.add_seat_token(th, game_id, player_id, self.clock())
            with self._global:
                self.tokens[th] = (game_id, player_id)
        return {"game_id": game_id, "player_id": player_id, "token": token}

    def reset_seat_token(self: GameService, game_id: str, player_id: str) -> dict[str, str]:
        """Replace every token for this seat (its rejoin link, other devices, claimed
        tokens) with one new token. The seat stays on its account. Returns the new
        credentials."""
        if not self.action_limiter.allow(player_id):
            raise ServiceError("rate_limited", "Slow down: too many requests.", 429)
        token = secrets.token_urlsafe(24)
        th = hash_token(token)
        with self._locked(game_id):
            # Under the game lock, so a concurrent removal or claim can't slip in between.
            if game.find_player(self._game(game_id), player_id) is None:
                raise ServiceError("not_found", "You have no seat in this game.", 404)
            with self._unsure.writing(game_id):
                self.store.reset_seat_tokens(game_id, player_id, th)
            self._revoke_token(game_id, player_id)
            with self._global:
                self.tokens[th] = (game_id, player_id)
        self.on_revoke(game_id, player_id)
        return {"game_id": game_id, "player_id": player_id, "token": token}
