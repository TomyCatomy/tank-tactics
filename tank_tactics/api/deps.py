"""FastAPI dependencies: the game service, the authenticated player, and the caller's
accounts.

A seat request carries two secrets: the seat token (``Authorization: Bearer``) and
the caller's session tokens (``X-Session``, comma-separated: the device account's
and, when signed in, the Google one's). The seat only opens for its owner's session.
Account endpoints (``/api/me...``) take their session as ``Authorization: Bearer``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..errors import ServiceError
from ..service import GameService
from ..store import User

_bearer = HTTPBearer(auto_error=False, description="The player token returned by create/join.")
_session_bearer = HTTPBearer(
    auto_error=False, scheme_name="SessionBearer", description="The session token returned by /api/auth/google."
)


def get_service(request: Request) -> GameService:
    return request.app.state.service


ServiceDep = Annotated[GameService, Depends(get_service)]


@dataclass(frozen=True)
class PlayerContext:
    service: GameService
    game_id: str
    player_id: str


def session_tokens(
    x_session: Annotated[str | None, Header(description="The caller's session tokens, comma-separated.")] = None,
) -> list[str]:
    return [t.strip() for t in (x_session or "").split(",") if t.strip()][:8]


SessionsDep = Annotated[list[str], Depends(session_tokens)]


def seat_token(creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> str | None:
    return creds.credentials if creds else None


SeatTokenDep = Annotated[str | None, Depends(seat_token)]


def current_player(game_id: str, service: ServiceDep, token: SeatTokenDep, sessions: SessionsDep) -> PlayerContext:
    """The player whose ``Authorization: Bearer <token>`` belongs to ``game_id`` (401
    otherwise), played by the account that owns the seat (403 ``account_required`` or
    ``google_account_required`` otherwise)."""
    player_id = service.authenticate(game_id, token, sessions)
    return PlayerContext(service, game_id, player_id)


PlayerDep = Annotated[PlayerContext, Depends(current_player)]


def session_token(creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_session_bearer)]) -> str:
    if creds is None:
        raise ServiceError("unauthorized", "Sign in first.", 401)
    return creds.credentials


SessionTokenDep = Annotated[str, Depends(session_token)]


def current_user(service: ServiceDep, token: SessionTokenDep) -> User:
    """The signed-in account (401 if the session is missing or expired)."""
    return service.session_user(token)


UserDep = Annotated[User, Depends(current_user)]


