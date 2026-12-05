"""Dead game cleanup, for the game service (NOTES.md 47-48). Two kinds of game are
deleted, with their seats, tokens, log and chat:

- a lobby that hasn't started ``lobby_max_age_days`` after it was created, whether or
  not anyone has joined it;
- a started game in which no player has acted (moved, shot, given, upgraded or voted)
  for ``idle_game_max_cycles`` AP ticks in a row.

The scheduler runs the sweep after each pass's ticks, so it also catches games that went
stale while the server was down."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from . import game

if TYPE_CHECKING:
    from .service import GameService

log = logging.getLogger("tank_tactics")
DAY = 86_400
E = game.EventType
PLAYER_ACTIONS = frozenset({E.MOVE, E.SHOOT, E.GIVE_AP, E.GIVE_HP, E.UPGRADE, E.JURY_VOTE})


def idle_ticks(state: game.GameState) -> int:
    """AP ticks since the last player action (or since the start, if there was none)."""
    n = 0
    for entry in reversed(state.log):
        if entry.event_type in PLAYER_ACTIONS:
            break
        if entry.event_type == E.AP_TICK:
            n += entry.details.get("ticks", 1)  # a catch-up entry stands for many (NOTES.md 18)
    return n


class CleanupMixin:
    def _why_stale(self: GameService, state: game.GameState, now: float) -> str | None:
        """Why the game should be deleted, as players are told, or None to keep it."""
        days, cycles = self.cfg.lobby_max_age_days, self.cfg.idle_game_max_cycles
        if state.status == "lobby" and days > 0 and state.created_at + days * DAY <= now:
            return f"This lobby was deleted because it didn't start within {days:g} days."
        if state.status == "active" and cycles > 0 and idle_ticks(state) >= cycles:
            return f"This game was deleted because no one acted in {cycles} AP ticks."
        return None

    def delete_stale_games(self: GameService) -> list[str]:
        """Delete every game that is past its limit. Returns the deleted game ids."""
        now = self.clock()
        stale = [gid for gid, s in list(self.games.items()) if self._why_stale(s, now)]
        return [gid for gid in stale if self._delete_if_stale(gid)]

    def _delete_if_stale(self: GameService, game_id: str) -> bool:
        with self._locked(game_id):
            state = self.games.get(game_id)
            reason = state and self._why_stale(state, self.clock())
            if not reason:
                return False  # changed, or gone, since the sweep looked
            with self._unsure.writing(game_id):
                self.store.delete_game(game_id)
            self._forget_game(game_id)
        log.info("deleted a %s game", state.status)  # no id: it is the invite link
        self.on_delete(game_id, reason)
        return True

    def _forget_game(self: GameService, game_id: str) -> None:
        """Drop everything in memory about a game that is no longer in the database. Its id
        stays taken, so an old invite or rejoin link can't open a new game."""
        with self._global:
            self.games.pop(game_id, None)
            self.messages.pop(game_id, None)
            self._archive.pop(game_id, None)
            for th in [th for th, (gid, _) in self.tokens.items() if gid == game_id]:
                del self.tokens[th]
        self.seat_index.replace_game(game_id, {})
