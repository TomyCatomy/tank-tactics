"""Optional "Sign in with Google" accounts.

Accounts are an extra layer over the per-game seat tokens: playing never requires
one. A signed-in player's seats are linked to their account, so they can list them
and open them on any device (``/api/me/games``, ``/claim``). Seats joined before
signing in are linked afterwards from their seat tokens (``/api/me/seats/link``).
"""
from __future__ import annotations

from fastapi import APIRouter, Request

from ...service import ServiceError
from ..deps import OptionalUserDep, ServiceDep, SessionTokenDep, UserDep
from ..google import InvalidGoogleToken
from ..schemas import (
    AuthConfig, Credentials, GoogleSignInRequest, LinkSeatsRequest, Ok, SeatOwners, SeatsLinked, SignedIn, UserGame,
    UserOut,
)

router = APIRouter(prefix="/api", tags=["accounts"])


@router.get("/auth/config")
def auth_config(request: Request, service: ServiceDep) -> AuthConfig:
    """Whether Google sign-in is available, and the client ID the browser needs for it;
    also whether hosts can connect a lobby to Discord."""
    return AuthConfig(google_client_id=service.cfg.google_client_id, discord_connect=request.app.state.discord is not None)


@router.post("/auth/google")
def sign_in_with_google(body: GoogleSignInRequest, request: Request, service: ServiceDep) -> SignedIn:
    """Exchange a Google ID token (the ``credential`` from Google Identity Services)
    for a session token. Send that as ``Authorization: Bearer`` to the account endpoints."""
    verify = request.app.state.google_verifier
    if verify is None:
        raise ServiceError("not_found", "Google sign-in is not enabled on this server.", 404)
    client = request.client.host if request.client else "unknown"
    if not service.login_limiter.allow(client):
        raise ServiceError("rate_limited", "Too many sign-in attempts. Try again in a minute.", 429)
    try:
        identity = verify(body.credential)
    except InvalidGoogleToken:
        raise ServiceError("unauthorized", "Google sign-in failed. Try again.", 401) from None
    return SignedIn(**service.sign_in(identity.sub, identity.name))


@router.post("/auth/logout")
def sign_out(token: SessionTokenDep, service: ServiceDep) -> Ok:
    """End this session. Seat tokens already saved on the device keep working."""
    service.sign_out(token)
    return Ok()


@router.get("/me")
def me(user: UserDep) -> UserOut:
    return UserOut(id=user.id, name=user.name)


@router.get("/me/games")
def my_games(user: UserDep, service: ServiceDep) -> list[UserGame]:
    """Every seat linked to your account, newest game first."""
    return [UserGame(**g) for g in service.user_games(user.id)]


@router.post("/me/seats/link")
def link_seats(body: LinkSeatsRequest, user: UserDep, service: ServiceDep) -> SeatsLinked:
    """Link seats this device already holds tokens for (joined before signing in) to your
    account, so they show up in ``/api/me/games`` on every device."""
    return SeatsLinked(linked=service.link_seats(user.id, body.tokens))


@router.post("/seats/owners")
def seat_owners(body: LinkSeatsRequest, user: OptionalUserDep, service: ServiceDep) -> SeatOwners:
    """For each seat token this device holds, whether its seat is linked to your account
    (send the session token), to another account, or to none. The client forgets seats
    that belong to an account it isn't signed in to."""
    return SeatOwners(owners=service.seat_owners(user.id if user else None, body.tokens))


@router.post("/me/games/{game_id}/claim")
def claim_seat(game_id: str, user: UserDep, service: ServiceDep) -> Credentials:
    """A fresh seat token for your seat in this game, to play it on this device."""
    return Credentials(**service.claim_seat(game_id, user.id))
