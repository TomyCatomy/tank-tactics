"""Accounts: users, their sign-in sessions, and which seats are theirs."""
from __future__ import annotations

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.engine import Connection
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
        self._write("add_auth_session", lambda replay: [
            # Housekeeping: drop this user's expired sessions.
            delete(AuthSessionRow).where(AuthSessionRow.user_id == user_id, AuthSessionRow.expires_at <= now),
            self._insert(AuthSessionRow).values(
                token_hash=token_hash, user_id=user_id, created_at=now, expires_at=expires_at,
            ).on_conflict_do_nothing(),
        ])

    def session_user(self, token_hash: str, now: float) -> tuple[User, float] | None:
        """The user a live (unexpired) session belongs to, and when it expires."""
        query = (
            select(UserRow.id, UserRow.name, AuthSessionRow.expires_at)
            .join(AuthSessionRow, AuthSessionRow.user_id == UserRow.id)
            .where(AuthSessionRow.token_hash == token_hash, AuthSessionRow.expires_at > now)
        )
        row = self._run("session_user", lambda conn: conn.execute(query).one_or_none())
        return None if row is None else (User(row.id, row.name), row.expires_at)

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

    def unlinked_seats(self, user_id: str, seats: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """Of these (game id, player id) seats, those worth linking to this user: no
        account has them, and the user holds no seat in their game."""
        games, players = [gid for gid, _ in seats], [pid for _, pid in seats]
        query = select(PlayerRow.game_id, PlayerRow.id, PlayerRow.user_id).where(
            PlayerRow.game_id.in_(games), or_(PlayerRow.id.in_(players), PlayerRow.user_id == user_id))
        rows = self._run("unlinked_seats", lambda conn: conn.execute(query).all())
        free = {(r.game_id, r.id) for r in rows if r.user_id is None}
        mine = {r.game_id for r in rows if r.user_id == user_id}
        return [seat for seat in seats if seat in free and seat[0] not in mine]

    def seat_owners(self, seats: list[tuple[str, str]]) -> dict[tuple[str, str], str | None]:
        """The account (user id, or None) each of these (game id, player id) seats belongs
        to. Seats that no longer exist are left out."""
        games, players = {gid for gid, _ in seats}, {pid for _, pid in seats}
        query = select(PlayerRow.game_id, PlayerRow.id, PlayerRow.user_id).where(
            PlayerRow.game_id.in_(games), PlayerRow.id.in_(players))
        rows = self._run("seat_owners", lambda conn: conn.execute(query).all())
        wanted = set(seats)
        return {(r.game_id, r.id): r.user_id for r in rows if (r.game_id, r.id) in wanted}

    def link_seat(self, game_id: str, player_id: str, user_id: str) -> bool:
        """Link an anonymous seat to this user. False (and no change) if the seat already
        belongs to an account, or the user already holds another seat in this game."""
        other = aliased(PlayerRow)
        taken = select(other.id).where(other.game_id == game_id, other.user_id == user_id).exists()
        free = and_(PlayerRow.user_id.is_(None), ~taken)

        def link(conn: Connection, may_be_ours: bool) -> bool:
            # On a second try, a seat that is already ours was linked by the first.
            query = update(PlayerRow).where(
                PlayerRow.id == player_id, PlayerRow.game_id == game_id,
                or_(free, PlayerRow.user_id == user_id) if may_be_ours else free,
            ).values(user_id=user_id)
            return conn.execute(query).rowcount == 1

        return self._run("link_seat", lambda c: link(c, False), replay=lambda c: link(c, True))

    def add_seat_token(self, token_hash: str, game_id: str, player_id: str, now: float) -> None:
        query = self._insert(SeatTokenRow).values(
            token_hash=token_hash, player_id=player_id, game_id=game_id, created_at=now).on_conflict_do_nothing()
        self._run("add_seat_token", lambda conn: conn.execute(query))

    def reset_seat_tokens(self, game_id: str, player_id: str, token_hash: str) -> None:
        """Make ``token_hash`` the seat's only token: the original is replaced, extra
        (claimed) tokens are deleted, and the seat is unlinked from its account, since
        whoever linked it may have done so with a leaked token."""
        self._write("reset_seat_tokens", lambda replay: [
            update(PlayerRow).where(PlayerRow.id == player_id, PlayerRow.game_id == game_id)
            .values(token_hash=token_hash, user_id=None),
            delete(SeatTokenRow).where(SeatTokenRow.player_id == player_id, SeatTokenRow.game_id == game_id),
        ])
