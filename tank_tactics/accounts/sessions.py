"""Accounts and their sessions, for the game service.

Every seat belongs to an account. A device that isn't signed in gets one of its own,
an anonymous *device account* (``new_device``); "Sign in with Google" gives the
other kind. Signing in moves the device account's seats to the Google account.
Clients send their session tokens with every seat request (see ``authorize``).
"""
from __future__ import annotations

import secrets
from typing import TYPE_CHECKING, Any, Sequence

from ..config import is_storable_text
from ..errors import ServiceError
from ..store import User, hash_token

if TYPE_CHECKING:
    from ..service import GameService

# A device keeps its account until it signs out (which wipes it) or its storage is cleared.
DEVICE_TTL = 10 * 365 * 86_400
MAX_SESSIONS = 4  # per request: a device sends its own and, if signed in, the Google one


class SessionsMixin:
    def new_device(self: GameService) -> dict[str, Any]:
        """A new device account and its session token, shown to the client once."""
        user, token = self._new_device()
        return {"token": token, "user": {"id": user.id, "name": user.name}}

    def _new_device(self: GameService) -> tuple[User, str]:
        now = self.clock()
        user, token = User(secrets.token_hex(8), "", google=False), secrets.token_urlsafe(32)
        self.store.add_device(user.id, hash_token(token), now, now + DEVICE_TTL)
        return user, token

    def sign_in(self: GameService, google_sub: str, name: str, sessions: Sequence[Any] = ()) -> dict[str, Any]:
        """Sign in (creating the account on first use) after the API has verified a
        Google ID token. Returns a new session token, shown to the client once. The
        seats of the device account in ``sessions``, if any, move to this account."""
        if not is_storable_text(google_sub):
            raise ServiceError("unauthorized", "Google sign-in failed. Try again.", 401)
        name = "".join(ch for ch in name if is_storable_text(ch))  # Google's name, not the player's typing
        name = " ".join(name.split())[:64] or "Player"
        now = self.clock()
        token = secrets.token_urlsafe(32)
        devices = [u for u in self.session_users(sessions) if not u.google]
        try:
            user = self.store.upsert_google_user(google_sub, name, secrets.token_hex(8), now)
            self.store.add_auth_session(hash_token(token), user.id, now, now + self.cfg.session_ttl_days * 86_400)
        finally:
            self.sessions.clear()  # the name may have changed
        for device in devices:
            self.merge_seats(device.id, user.id)
        return {"token": token, "user": {"id": user.id, "name": user.name}}

    def session_user(self: GameService, token: str | None) -> User:
        """The user a session token belongs to (401 if missing, unknown or expired)."""
        if not token:
            raise ServiceError("unauthorized", "Sign in first.", 401)
        user = self.sessions.user(hash_token(token)) if is_storable_text(token) else None
        if user is None:
            raise ServiceError("unauthorized", "Your sign-in has expired. Sign in again.", 401)
        return user

    def session_users(self: GameService, tokens: Sequence[Any]) -> list[User]:
        """The accounts of these session tokens (untrusted values). Unknown or expired
        ones are left out: without them, a seat request just isn't the owner's."""
        out: list[User] = []
        for token in list(dict.fromkeys(t for t in tokens if isinstance(t, str) and t))[:MAX_SESSIONS]:
            user = self.sessions.user(hash_token(token)) if is_storable_text(token) else None
            if user is not None and user not in out:
                out.append(user)
        return out

    def sign_out(self: GameService, token: str, others: Sequence[Any] = ()) -> None:
        """End this session and any others the device sends along (its device account's,
        whose seats then stay with that account, out of reach)."""
        hashes = [hash_token(t) for t in [token, *others] if isinstance(t, str) and is_storable_text(t)]
        try:
            self.store.delete_auth_sessions(hashes[:MAX_SESSIONS + 1])
        finally:
            self.sessions.clear()

    def user_games(self: GameService, user_id: str) -> list[dict[str, Any]]:
        """The seats an account holds, newest game first."""
        return [
            {"game_id": s.game_id, "lobby_name": s.lobby_name, "player_id": s.player_id, "name": s.name,
             "status": s.status, "is_host": s.is_host}
            for s in self.store.user_seats(user_id)
        ]
