"""Seat ownership, for the game service: a seat token only opens its seat together with
a session of the account that owns it.

Seats from before device accounts have no owner: the first account to present the
token claims it (``_adopt``). Anyone holding the token of a seat on a device account
can move it to their own (``take_seat``, which rejoin links do); a seat on a Google
account only opens on sessions signed in to it, and stays there.
"""
from __future__ import annotations

from contextlib import ExitStack
from typing import TYPE_CHECKING, Any, Sequence

from ..config import is_storable_text
from ..errors import ServiceError
from ..store import Owner, User, hash_token

if TYPE_CHECKING:
    from ..service import GameService


def not_yours(owner: Owner | None) -> ServiceError:
    if owner is not None and owner.google:
        return ServiceError("google_account_required", "This tank is on a Google account. Sign in with that "
                            "account to play it here.", 403)
    return ServiceError("account_required", "This tank is played from another device now. Open its rejoin "
                        "link here to move it to this device.", 403)


class OwnershipMixin:
    def seat_of(self: GameService, game_id: str, token: Any) -> str:
        """The player id a seat token (untrusted, any JSON value) opens in ``game_id``."""
        if not token:
            raise ServiceError("unauthorized", "Missing player token.", 401)
        if not isinstance(token, str) or not is_storable_text(token):
            raise ServiceError("unauthorized", "Invalid player token for this game.", 401)
        hit = self.tokens.get(hash_token(token))
        if hit is None or hit[0] != game_id:
            raise ServiceError("unauthorized", "Invalid player token for this game.", 401)
        return hit[1]

    def authorize(self: GameService, game_id: str, token: Any, sessions: Sequence[Any]) -> tuple[str, frozenset[str]]:
        """The player a seat token opens, checked against the caller's session tokens,
        and the caller's account ids. 403 ``account_required`` /
        ``google_account_required`` if the seat belongs to another account."""
        player_id = self.seat_of(game_id, token)
        users = self.session_users(sessions)
        ids = frozenset(u.id for u in users)
        owner = self.seat_index.owner(game_id, player_id)
        if owner is None:
            owner = self._adopt(game_id, player_id, users)
        if owner.user_id not in ids:
            raise not_yours(owner)
        return player_id, ids

    def recheck(self: GameService, game_id: str, token: Any, player_id: str, accounts: frozenset[str]) -> None:
        """Raise if ``authorize``'s answer no longer holds: the token was reset, or the seat
        moved to an account outside ``accounts``. Memory only, so the WebSocket can call it on
        the event loop right after registering, which closes the gap a reset or move could
        otherwise slip through while ``authorize`` ran in a thread."""
        if self.seat_of(game_id, token) != player_id:
            raise ServiceError("unauthorized", "Invalid player token for this game.", 401)
        owner = self.seat_index.owner(game_id, player_id)
        if owner is None or owner.user_id not in accounts:
            raise not_yours(owner)

    def authenticate(self: GameService, game_id: str, token: Any, sessions: Sequence[Any]) -> str:
        return self.authorize(game_id, token, sessions)[0]

    def _owner_for(self: GameService, game_id: str, users: Sequence[User]) -> Owner:
        """Who gets a new (or newly claimed) seat in this game: the Google account, unless
        it already has a seat here, else the device's. Call under the game's lock."""
        google = next((u for u in users if u.google), None)
        if google is not None and not self.seat_index.seats_of(google.id, game_id):
            return Owner(google.id, True)
        device = next((u for u in users if not u.google), None)
        if device is not None:
            return Owner(device.id, False)
        if google is not None:
            raise ServiceError("already_joined", "You already have a tank in this game on your Google account.", 409)
        raise ServiceError("account_required", "Send this device's session with the seat token.", 403)

    def _set_owners(self: GameService, moves: list[tuple[str, str, Owner]]) -> None:
        """Write new owners, then remember them. Call holding every game's lock."""
        if not moves:
            return
        with ExitStack() as stack:
            for gid in sorted({gid for gid, _, _ in moves}):
                stack.enter_context(self._unsure.writing(gid))
            self.store.set_seat_owners([(gid, pid, owner.user_id) for gid, pid, owner in moves])
        for gid, pid, owner in moves:
            self.seat_index.set(gid, pid, owner)

    def _adopt(self: GameService, game_id: str, player_id: str, users: Sequence[User]) -> Owner:
        """A seat with no owner yet (from before device accounts) goes to the first
        account that presents its token."""
        with self._locked(game_id):
            owner = self.seat_index.owner(game_id, player_id)
            if owner is None:
                owner = self._owner_for(game_id, users)
                self._set_owners([(game_id, player_id, owner)])
        return owner

    def take_seat(self: GameService, game_id: str, token: Any, sessions: Sequence[Any]) -> dict[str, str]:
        """Move a seat to the caller's account (opening a rejoin link does this). Its old
        device loses it: their sockets are closed. A seat on a Google account can't be
        moved; it only opens on sessions signed in to that account."""
        player_id = self.seat_of(game_id, token)
        users = self.session_users(sessions)
        if not self.action_limiter.allow(player_id):
            raise ServiceError("rate_limited", "Slow down: too many requests.", 429)
        with self._locked(game_id):
            owner = self.seat_index.owner(game_id, player_id)
            if owner is not None and owner.user_id in {u.id for u in users}:
                return {"game_id": game_id, "player_id": player_id, "token": token}
            if owner is not None and owner.google:
                raise not_yours(owner)
            new = self._owner_for(game_id, users)
            self._set_owners([(game_id, player_id, new)])
        self.on_owner_change(game_id, player_id, frozenset({new.user_id}))
        return {"game_id": game_id, "player_id": player_id, "token": token}
