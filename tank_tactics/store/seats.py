"""Seats: which account owns each one, and its extra tokens.

The service keeps every seat's owner in memory (``owner_index`` at boot) and checks
it on each request, so writes here only follow changes it has already decided on.
"""
from __future__ import annotations

from sqlalchemy import delete, select, update

from .base import StoreBase
from .records import Owner, Seat
from .schema import GameRow, PlayerRow, SeatTokenRow, UserRow

Moves = list[tuple[str, str, str]]  # (game id, player id, new owner's user id)


class SeatStore(StoreBase):
    def owner_index(self, game_id: str | None = None) -> dict[tuple[str, str], Owner | None]:
        """(game id, player id) -> the seat's owner, for every seat or those of ``game_id``."""
        query = (
            select(PlayerRow.game_id, PlayerRow.id, PlayerRow.user_id, UserRow.google_sub.is_not(None).label("google"))
            .outerjoin(UserRow, UserRow.id == PlayerRow.user_id)
        )
        if game_id is not None:
            query = query.where(PlayerRow.game_id == game_id)
        return self._run("owner_index", lambda conn: {
            (r.game_id, r.id): Owner(r.user_id, bool(r.google)) if r.user_id else None for r in conn.execute(query)})

    def set_seat_owners(self, moves: Moves) -> None:
        """Give each seat its new owner, in one transaction. Safe to run twice."""
        self._write("set_seat_owners", lambda replay: [
            update(PlayerRow).where(PlayerRow.id == pid, PlayerRow.game_id == gid).values(user_id=uid)
            for gid, pid, uid in moves
        ])

    def user_seats(self, user_id: str) -> list[Seat]:
        """Every seat this user holds, newest game first."""
        query = (
            select(PlayerRow.game_id, PlayerRow.id, PlayerRow.name, GameRow.status, PlayerRow.is_host,
                   GameRow.created_at, GameRow.config)
            .join(GameRow, GameRow.id == PlayerRow.game_id)
            .where(PlayerRow.user_id == user_id)
            .order_by(GameRow.created_at.desc(), PlayerRow.seq)
        )
        # Games saved before lobbies could be named have no "lobby_name" key.
        return self._run("user_seats", lambda conn: [
            Seat(*r[:-1], lobby_name=r.config.get("lobby_name")) for r in conn.execute(query)])

    def add_seat_token(self, token_hash: str, game_id: str, player_id: str, now: float) -> None:
        query = self._insert(SeatTokenRow).values(
            token_hash=token_hash, player_id=player_id, game_id=game_id, created_at=now).on_conflict_do_nothing()
        self._run("add_seat_token", lambda conn: conn.execute(query))

    def reset_seat_tokens(self, game_id: str, player_id: str, token_hash: str) -> None:
        """Make ``token_hash`` the seat's only token: the original is replaced and extra
        (claimed) tokens are deleted. The seat stays with its owner."""
        self._write("reset_seat_tokens", lambda replay: [
            update(PlayerRow).where(PlayerRow.id == player_id, PlayerRow.game_id == game_id)
            .values(token_hash=token_hash),
            delete(SeatTokenRow).where(SeatTokenRow.player_id == player_id, SeatTokenRow.game_id == game_id),
        ])
