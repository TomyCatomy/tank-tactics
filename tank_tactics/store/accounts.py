"""Accounts (Google and device ones) and their sessions."""
from __future__ import annotations

from typing import Iterable

from sqlalchemy import delete, select

from .base import StoreBase
from .records import User
from .schema import AuthSessionRow, UserRow


class AccountStore(StoreBase):
    def upsert_google_user(self, sub: str, name: str, new_id: str, now: float) -> User:
        """The user for this Google subject, created on first sign-in. The stored name
        follows the Google profile name."""
        query = (
            self._insert(UserRow).values(id=new_id, google_sub=sub, name=name, created_at=now)
            .on_conflict_do_update(index_elements=[UserRow.google_sub], set_={"name": name})
            .returning(UserRow.id, UserRow.name)
        )
        return self._run("upsert_google_user", lambda conn: User(*conn.execute(query).one(), google=True))

    def add_device(self, user_id: str, token_hash: str, now: float, expires_at: float) -> None:
        """A new anonymous account for a device that isn't signed in, and its session."""
        self._write("add_device", lambda replay: [
            self._insert(UserRow).values(id=user_id, google_sub=None, name="", created_at=now).on_conflict_do_nothing(),
            self._insert(AuthSessionRow).values(
                token_hash=token_hash, user_id=user_id, created_at=now, expires_at=expires_at,
            ).on_conflict_do_nothing(),
        ])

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
            select(UserRow.id, UserRow.name, UserRow.google_sub, AuthSessionRow.expires_at)
            .join(AuthSessionRow, AuthSessionRow.user_id == UserRow.id)
            .where(AuthSessionRow.token_hash == token_hash, AuthSessionRow.expires_at > now)
        )
        row = self._run("session_user", lambda conn: conn.execute(query).one_or_none())
        return None if row is None else (User(row.id, row.name, row.google_sub is not None), row.expires_at)

    def delete_auth_sessions(self, token_hashes: Iterable[str]) -> None:
        query = delete(AuthSessionRow).where(AuthSessionRow.token_hash.in_(list(token_hashes)))
        self._run("delete_auth_sessions", lambda conn: conn.execute(query))
