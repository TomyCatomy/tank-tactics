"""Accounts: users, their sign-in sessions, and which seats are theirs."""
from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.orm import aliased

from .base import StoreBase
from .records import Seat, User
from .schema import AuthSessionRow, GameRow, PlayerRow, SeatTokenRow, UserRow


class AccountStore(StoreBase):
    def upsert_google_user(self, sub: str, name: str, new_id: str, now: float) -> User:
        """The user for this Google subject, created on first sign-in. The stored name
        follows the Google profile name."""
        query = (
            self._insert(UserRow).values(id=new_id, google_sub=sub, name=name, created_at=now)
            .on_conflict_do_update(index_elements=[UserRow.google_sub], set_={"name": name})
            .returning(UserRow.id, UserRow.name)
        )
        return self._run("upsert_google_user", lambda conn: User(*conn.execute(query).one()))

    def add_auth_session(self, token_hash: str, user_id: str, now: float, expires_at: float) -> None:
        self._write("add_auth_session", [
            # Housekeeping: drop this user's expired sessions.
            delete(AuthSessionRow).where(AuthSessionRow.user_id == user_id, AuthSessionRow.expires_at <= now),
            self._insert(AuthSessionRow).values(
                token_hash=token_hash, user_id=user_id, created_at=now, expires_at=expires_at),
        ])

    def session_user(self, token_hash: str, now: float) -> User | None:
        """The user a live (unexpired) session belongs to."""
        query = (
            select(UserRow.id, UserRow.name)
            .join(AuthSessionRow, AuthSessionRow.user_id == UserRow.id)
            .where(AuthSessionRow.token_hash == token_hash, AuthSessionRow.expires_at > now)
        )
        row = self._run("session_user", lambda conn: conn.execute(query).one_or_none())
        return None if row is None else User(row.id, row.name)

    def delete_auth_session(self, token_hash: str) -> None:
        query = delete(AuthSessionRow).where(AuthSessionRow.token_hash == token_hash)
        self._run("delete_auth_session", lambda conn: conn.execute(query))

    def user_seats(self, user_id: str) -> list[Seat]:
        """Every seat this user holds, newest game first."""
        query = (
            select(PlayerRow.game_id, PlayerRow.id, PlayerRow.name, GameRow.status, PlayerRow.is_host,
                   GameRow.created_at, GameRow.config)
            .join(GameRow, GameRow.id == PlayerRow.game_id)
            .where(PlayerRow.user_id == user_id)
            .order_by(GameRow.created_at.desc())
        )
        # Games saved before lobbies could be named have no "lobby_name" key.
        return self._run("user_seats", lambda conn: [
            Seat(*r[:-1], lobby_name=r.config.get("lobby_name")) for r in conn.execute(query)])

    def user_seat(self, game_id: str, user_id: str) -> str | None:
        """The player id this user holds in this game, if any."""
        query = select(PlayerRow.id).where(PlayerRow.game_id == game_id, PlayerRow.user_id == user_id)
        return self._run("user_seat", lambda conn: conn.execute(query).scalars().first())

    def link_seat(self, game_id: str, player_id: str, user_id: str) -> bool:
        """Link an anonymous seat to this user. False (and no change) if the seat already
        belongs to an account, or the user already holds another seat in this game."""
        other = aliased(PlayerRow)
        taken = select(other.id).where(other.game_id == game_id, other.user_id == user_id).exists()
        query = update(PlayerRow).where(
            PlayerRow.id == player_id, PlayerRow.game_id == game_id, PlayerRow.user_id.is_(None), ~taken
        ).values(user_id=user_id)
        return self._run("link_seat", lambda conn: conn.execute(query).rowcount == 1)

    def add_seat_token(self, token_hash: str, game_id: str, player_id: str, now: float) -> None:
        query = self._insert(SeatTokenRow).values(
            token_hash=token_hash, player_id=player_id, game_id=game_id, created_at=now)
        self._run("add_seat_token", lambda conn: conn.execute(query))

    def reset_seat_tokens(self, game_id: str, player_id: str, token_hash: str) -> None:
        """Make ``token_hash`` the seat's only token: the original is replaced, extra
        (claimed) tokens are deleted, and the seat is unlinked from its account, since
        whoever linked it may have done so with a leaked token."""
        self._write("reset_seat_tokens", [
            update(PlayerRow).where(PlayerRow.id == player_id, PlayerRow.game_id == game_id)
            .values(token_hash=token_hash, user_id=None),
            delete(SeatTokenRow).where(SeatTokenRow.player_id == player_id, SeatTokenRow.game_id == game_id),
        ])
