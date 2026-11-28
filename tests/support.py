"""Plain helpers shared by the backend and frontend test suites.

Fixtures live in each suite's ``conftest.py``; these are ordinary functions that
tests import directly.
"""
from __future__ import annotations

import random
from typing import Any

from sqlalchemy import update

from tank_tactics import game
from tank_tactics.api.google import GoogleIdentity, InvalidGoogleToken
from tank_tactics.config import GameConfig, ServerConfig
from tank_tactics.database import make_engine
from tank_tactics.service import GameService
from tank_tactics.store import Store
from tank_tactics.store.schema import PlayerRow

T0 = 999_960.0  # a round minute: scheduled events (AP ticks, the time limit) fall on whole minutes
DAY = 86_400

# The rules tests were written against these settings, which used to be the defaults. Pinning
# them keeps each test's AP arithmetic independent of the lobby defaults; the defaults
# themselves are checked in test_game.py::test_new_game_defaults.
BASE_RULES: dict[str, Any] = {"start": {"ap": 1}, "actions": {"loot_on_kill": True}, "jury": {"enabled": False}}


def with_base_rules(config: dict[str, Any] | None) -> dict[str, Any]:
    """``config`` layered over BASE_RULES (one level deep: sections are merged)."""
    out = {k: dict(v) for k, v in BASE_RULES.items()}
    for k, v in (config or {}).items():
        out[k] = {**out[k], **v} if isinstance(v, dict) and k in out else v
    return out


# -- pure rules engine ----------------------------------------------------------------

def make_active(
    positions: dict[str, tuple[int, int]],
    board_size: int = 10,
    now: float = T0,
    **config: Any,
) -> game.GameState:
    """An active game with tanks at fixed positions. The first id is the host.

    Config sections are keyword arguments, layered over BASE_RULES:
    ``make_active(pos, jury={"enabled": True})``.
    """
    cfg = GameConfig.parse(with_base_rules(config))
    ids = list(positions)
    state = game.create_game("game1", ids[0], ids[0].upper(), cfg, now)
    for pid in ids[1:]:
        game.add_player(state, pid, pid.upper(), now)
    game.start_game(state, ids[0], now, random.Random(1))
    state.board_size = board_size
    for pl in state.players:
        pl.x, pl.y = positions[pl.id]
    return state


def p(state: game.GameState, pid: str) -> game.Player:
    return game.get_player(state, pid)


# -- service ------------------------------------------------------------------------------

class Clock:
    """A settable clock to inject into GameService (advance with ``clock.t += ...``)."""

    def __init__(self, t: float = T0):
        self.t = t

    def __call__(self) -> float:
        return self.t


def make_service(path: str = ":memory:", clock: Clock | None = None, **server_cfg: Any) -> tuple[GameService, Clock]:
    """A GameService on SQLite (in memory by default) with a fake clock and seeded RNG."""
    clock = clock or Clock()
    server_cfg.setdefault("allow_debug", True)  # tests use debug options; pass False to test the lock
    svc = GameService(Store(make_engine(path)), ServerConfig(**server_cfg), clock=clock, rng=random.Random(42))
    return svc, clock


def setup_game(svc: GameService, names=("Ann", "Bob", "Cat"), config=None):
    """Create, join and start a game (on BASE_RULES). Returns (game_id, player_ids, credentials)."""
    host = svc.create_game(names[0], with_base_rules(config))
    gid = host["game_id"]
    players = [host] + [svc.join_game(gid, n) for n in names[1:]]
    svc.start_game(gid, host["player_id"])
    return gid, [pl["player_id"] for pl in players], players


def place(svc: GameService, gid: str, positions: dict[str, tuple[int, int]]) -> None:
    """Put tanks at fixed tiles (and persist), bypassing the random start placement."""
    s = svc.games[gid]
    for pid, (x, y) in positions.items():
        pl = game.get_player(s, pid)
        pl.x, pl.y = x, y
    svc.store.save(s)


# -- seats and accounts ------------------------------------------------------------------

def sessions_of(p: dict, *more: str | None) -> list[str]:
    """The session tokens to play a seat with: the device account ``create``/``join``
    made for it (``p["session"]``, when the caller sent none), plus ``more``."""
    return [s for s in (p.get("session"), *more) if s]


def seat_auth(p: dict, *more: str | None) -> dict[str, str]:
    """HTTP headers to act as the seat in ``p`` (credentials from create/join)."""
    headers = {"Authorization": f"Bearer {p['token']}"}
    if sessions_of(p, *more):
        headers["X-Session"] = ", ".join(sessions_of(p, *more))
    return headers


def ws_auth(p: dict, *more: str | None) -> dict[str, Any]:
    """The WebSocket's first message, to watch the game as the seat in ``p``."""
    return {"type": "auth", "token": p["token"], "sessions": sessions_of(p, *more)}


def unclaim(svc: GameService, game_id: str, player_id: str) -> None:
    """Make a seat as old ones are: on no account (from before device accounts)."""
    with svc.store.engine.begin() as conn:
        conn.execute(update(PlayerRow).where(PlayerRow.id == player_id).values(user_id=None))
    svc.seat_index.set(game_id, player_id, None)


# -- Google sign-in ------------------------------------------------------------------------

FAKE_GOOGLE_CLIENT_ID = "test-client.apps.googleusercontent.com"


def fake_google_verifier(credential: str) -> GoogleIdentity:
    """Stands in for real Google ID-token checks: accepts ``good:<sub>:<name>``."""
    parts = credential.split(":")
    if len(parts) != 3 or parts[0] != "good":
        raise InvalidGoogleToken("bad")
    return GoogleIdentity(sub=parts[1], name=parts[2])
