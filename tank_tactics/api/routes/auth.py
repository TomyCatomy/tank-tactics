"""Accounts: a device's own anonymous one, and optional "Sign in with Google".

Every seat belongs to an account. A device that isn't signed in plays with its device
account (``/api/auth/device``). Signing in with Google moves the device account's
seats to the Google account, which lists them and opens them on any device
(``/api/me/games``, ``/claim``). Seats from before device accounts are claimed from
their seat tokens (``/api/me/seats/link``).
"""
from __future__ import annotations

from fastapi import APIRouter, Request

from ...errors import ServiceError
from ..deps import ServiceDep, SessionsDep, SessionTokenDep, UserDep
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


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/auth/device")
def new_device(request: Request, service: ServiceDep) -> SignedIn:
    """A new anonymous account for this device, and its session token: send it as
    ``X-Session`` with every seat request."""
    if not service.device_limiter.allow(_client(request)):
        raise ServiceError("rate_limited", "Too many new devices. Try again in a minute.", 429)
    return SignedIn(**service.new_device())


@router.post("/auth/google")
def sign_in_with_google(body: GoogleSignInRequest, request: Request, service: ServiceDep,
                        sessions: SessionsDep) -> SignedIn:
    """Exchange a Google ID token (the ``credential`` from Google Identity Services)
    for a session token. Send that as ``Authorization: Bearer`` to the account endpoints.
    The seats of the device account in ``X-Session`` move to the Google account, except
    a second seat in a game, which stays with the device account."""
    verify = request.app.state.google_verifier
    if verify is None:
        raise ServiceError("not_found", "Google sign-in is not enabled on this server.", 404)
    if not service.login_limiter.allow(_client(request)):
        raise ServiceError("rate_limited", "Too many sign-in attempts. Try again in a minute.", 429)
    try:
        identity = verify(body.credential)
    except InvalidGoogleToken:
        raise ServiceError("unauthorized", "Google sign-in failed. Try again.", 401) from None
    return SignedIn(**service.sign_in(identity.sub, identity.name, sessions))


@router.post("/auth/logout")
def sign_out(token: SessionTokenDep, service: ServiceDep, sessions: SessionsDep) -> Ok:
    """End this session, and those in ``X-Session`` (the device account's: the client
    wipes the device and starts a new one)."""
    service.sign_out(token, sessions)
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
    """Claim the seats no account has yet (from before device accounts) that this device
    holds tokens for. A Google account skips games where it already has a seat."""
    return SeatsLinked(linked=service.link_seats(user, body.tokens))


@router.post("/seats/owners")
def seat_owners(body: LinkSeatsRequest, sessions: SessionsDep, service: ServiceDep) -> SeatOwners:
    """For each seat token this device holds, whether its seat is on one of your accounts
    (``X-Session``), on another account, or on none yet. The client forgets seats that
    belong to another account."""
    return SeatOwners(owners=service.seat_owners(sessions, body.tokens))


@router.post("/me/games/{game_id}/claim")
def claim_seat(game_id: str, user: UserDep, service: ServiceDep) -> Credentials:
    """A fresh seat token for your seat in this game, to play it on this device."""
    return Credentials(**service.claim_seat(game_id, user.id))
