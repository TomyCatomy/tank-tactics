"""Creating, finding and joining games, and reading a player's view of one."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from ... import game, recurrence
from ...config import GameConfig
from ...errors import ServiceError
from ..deps import PlayerDep, SeatTokenDep, ServiceDep, SessionsDep
from ..schemas import CreateGameRequest, Credentials, GameInfo, JoinRequest, SchedulePreview, SchedulePreviewRequest

router = APIRouter(prefix="/api", tags=["games"])


@router.get("/defaults")
def defaults(service: ServiceDep) -> dict[str, Any]:
    """The default game rules (what the create form starts from), and the time zones
    the AP schedule accepts."""
    return {"config": GameConfig().model_dump(), "allow_debug": service.cfg.allow_debug, "colors": game.PLAYER_COLORS,
            "timezones": recurrence.timezones()}


@router.post("/schedule/preview")
def schedule_preview(body: SchedulePreviewRequest, service: ServiceDep, request: Request) -> SchedulePreview:
    """Check an AP schedule (``ap.rrule`` + ``ap.timezone``) the way the lobby will, and
    return the normalized rule and a human-readable summary.
    An invalid rule is a 400 with code ``invalid_schedule`` and a message to show inline."""
    client = request.client.host if request.client else "unknown"
    if not service.preview_limiter.allow(client):
        raise ServiceError("rate_limited", "Slow down: too many schedule previews.", 429)
    return SchedulePreview(**service.preview_schedule(body.rrule, body.timezone))


@router.post("/games", status_code=201)
def create_game(body: CreateGameRequest, service: ServiceDep, sessions: SessionsDep) -> Credentials:
    """Create a game; the caller becomes its host. The seat goes to the caller's account
    (``X-Session``), the Google one if signed in; without one, to a new device account
    whose session comes back as ``session``."""
    return Credentials(**service.create_game(body.name, body.config, sessions))


@router.get("/games/{game_id}")
def game_info(game_id: str, service: ServiceDep) -> GameInfo:
    """Public lobby info for the invite page. Needs no token."""
    return GameInfo(**service.public_info(game_id))


@router.post("/games/{game_id}/join", status_code=201)
def join_game(game_id: str, body: JoinRequest, service: ServiceDep, sessions: SessionsDep) -> Credentials:
    """Join a game that hasn't started yet. The seat goes to the caller's account, as on
    create. A Google account holds one seat per game: a second goes to the device's
    account if its session is sent too (debug local seats), else it is a 409."""
    return Credentials(**service.join_game(game_id, body.name, sessions))


@router.get("/games/{game_id}/state")
def game_state(player: PlayerDep) -> dict[str, Any]:
    """The caller's fog-of-war-redacted view (the same payload the WebSocket pushes)."""
    return player.service.view(player.game_id, player.player_id)


@router.post("/games/{game_id}/reset-link")
def reset_link(player: PlayerDep) -> Credentials:
    """Replace the caller's seat token, so every older copy of it (rejoin links, other
    devices) stops working, and their live connections are closed. The seat stays on its account."""
    return Credentials(**player.service.reset_seat_token(player.game_id, player.player_id))


@router.post("/games/{game_id}/take")
def take_seat(game_id: str, service: ServiceDep, token: SeatTokenDep, sessions: SessionsDep) -> Credentials:
    """Move the seat whose token this is to the caller's account (opening a rejoin link
    does this): the device that had it loses it. A seat on a Google account can't be
    moved (403 ``google_account_required``): sign in to that account instead."""
    return Credentials(**service.take_seat(game_id, token, sessions))
