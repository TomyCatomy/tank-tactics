"""Accounts: users, their sign-in sessions, and which seats are theirs."""
from __future__ import annotations

from sqlalchemy import delete, select

from .base import StoreBase
from .records import Seat, User
from .schema import AuthSessionRow, GameRow, PlayerRow, SeatTokenRow, UserRow


class AccountStore(StoreBase):
    def upsert_google_user(self, sub: str, name: str, new_id: str, now: float) -> User:
        """The user for this Google subject, created on first sign-in. The stored name
        follows the Google profile name."""
        with self._session("upsert_google_user", write=True) as session:
            row = session.scalars(select(UserRow).where(UserRow.google_sub == sub)).one_or_none()
            if row is None:
                row = UserRow(id=new_id, google_sub=sub, name=name, created_at=now)
                session.add(row)
            else:
                row.name = name
            return User(row.id, row.name)

    def add_auth_session(self, token_hash: str, user_id: str, now: float, expires_at: float) -> None:
        with self._session("add_auth_session", write=True) as session:
            # Housekeeping: drop this user's expired sessions.
            session.execute(delete(AuthSessionRow).where(
                AuthSessionRow.user_id == user_id, AuthSessionRow.expires_at <= now))
            session.add(AuthSessionRow(token_hash=token_hash, user_id=user_id, created_at=now, expires_at=expires_at))

    def session_user(self, token_hash: str, now: float) -> User | None:
        """The user a live (unexpired) session belongs to."""
        with self._session("session_user") as session:
            row = session.execute(
                select(UserRow.id, UserRow.name)
                .join(AuthSessionRow, AuthSessionRow.user_id == UserRow.id)
                .where(AuthSessionRow.token_hash == token_hash, AuthSessionRow.expires_at > now)
            ).one_or_none()
            return None if row is None else User(row.id, row.name)

    def delete_auth_session(self, token_hash: str) -> None:
        with self._session("delete_auth_session", write=True) as session:
            session.execute(delete(AuthSessionRow).where(AuthSessionRow.token_hash == token_hash))

    def user_seats(self, user_id: str) -> list[Seat]:
        """Every seat this user holds, newest game first."""
        with self._session("user_seats") as session:
            rows = session.execute(
                select(PlayerRow.game_id, PlayerRow.id, PlayerRow.name, GameRow.status, PlayerRow.is_host,
                       GameRow.created_at, GameRow.config)
                .join(GameRow, GameRow.id == PlayerRow.game_id)
                .where(PlayerRow.user_id == user_id)
                .order_by(GameRow.created_at.desc())
            )
            # Games saved before lobbies could be named have no "lobby_name" key.
            return [Seat(*r[:-1], lobby_name=r.config.get("lobby_name")) for r in rows]

    def user_seat(self, game_id: str, user_id: str) -> str | None:
        """The player id this user holds in this game, if any."""
        with self._session("user_seat") as session:
            return session.scalars(
                select(PlayerRow.id).where(PlayerRow.game_id == game_id, PlayerRow.user_id == user_id)
            ).first()

    def link_seat(self, game_id: str, player_id: str, user_id: str) -> bool:
        """Link an anonymous seat to this user. False (and no change) if the seat already
        belongs to an account, or the user already holds another seat in this game."""
        with self._session("link_seat", write=True) as session:
            row = session.get(PlayerRow, player_id)
            if row is None or row.game_id != game_id or row.user_id is not None:
                return False
            taken = select(PlayerRow.id).where(PlayerRow.game_id == game_id, PlayerRow.user_id == user_id)
            if session.scalars(taken).first() is not None:
                return False
            row.user_id = user_id
            return True

    def add_seat_token(self, token_hash: str, game_id: str, player_id: str, now: float) -> None:
        with self._session("add_seat_token", write=True) as session:
            session.add(SeatTokenRow(token_hash=token_hash, player_id=player_id, game_id=game_id, created_at=now))

    def reset_seat_tokens(self, game_id: str, player_id: str, token_hash: str) -> bool:
        """Make ``token_hash`` the seat's only token: the original is replaced, extra
        (claimed) tokens are deleted, and the seat is unlinked from its account, since
        whoever linked it may have done so with a leaked token. False if there is no such seat."""
        with self._session("reset_seat_tokens", write=True) as session:
            row = session.get(PlayerRow, player_id)
            if row is None or row.game_id != game_id:
                return False
            row.token_hash, row.user_id = token_hash, None
            session.execute(delete(SeatTokenRow).where(SeatTokenRow.player_id == player_id))
            return True
