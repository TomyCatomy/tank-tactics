"""Live updates: tracks WebSocket connections and pushes per-viewer state on every change."""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, Coroutine

from fastapi import WebSocket

from .. import game
from ..service import GameService
from .notify import discord_lines, post_discord

log = logging.getLogger("tank_tactics")


class Hub:
    def __init__(self, service: GameService):
        self.service = service
        self.sockets: dict[str, dict[WebSocket, str]] = {}  # game id -> {socket: player id}
        self.accounts: dict[WebSocket, frozenset[str]] = {}  # socket -> the account ids it presented
        self.wake = asyncio.Event()  # set on every change so the scheduler recomputes its sleep
        self._loop: asyncio.AbstractEventLoop | None = None
        self._tasks: set[asyncio.Task[Any]] = set()
        # Called on the event loop with (game id, new log entries) after every change.
        self.listeners: list[Callable[[str, list[game.LogEntry]], None]] = []

    def attach(self, loop: asyncio.AbstractEventLoop) -> None:
        """Start receiving change notifications from the service."""
        self._loop = loop
        self.service.on_change = self._on_change
        self.service.on_revoke = self._on_revoke
        self.service.on_owner_change = self._on_owner_change
        self.service.on_delete = self._on_delete

    def spawn(self, coro: Coroutine[Any, Any, Any]) -> None:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # -- connections ------------------------------------------------------------------

    def connect(self, game_id: str, ws: WebSocket, player_id: str, accounts: frozenset[str] = frozenset()) -> None:
        self.sockets.setdefault(game_id, {})[ws] = player_id
        self.accounts[ws] = accounts

    def disconnect(self, game_id: str, ws: WebSocket) -> None:
        self.sockets.get(game_id, {}).pop(ws, None)
        self.accounts.pop(ws, None)

    async def send_state(self, game_id: str, ws: WebSocket, player_id: str) -> None:
        await ws.send_json({"type": "state", "state": self.service.view(game_id, player_id)})

    async def broadcast(self, game_id: str) -> None:
        state = self.service.get(game_id)
        for ws, pid in list(self.sockets.get(game_id, {}).items()):
            try:
                if state is None or game.find_player(state, pid) is None:
                    # Left or was removed from the lobby: tell them, and stop pushing.
                    await ws.send_json({"type": "error", "error": {
                        "code": "not_in_game", "message": "You are no longer in this game."}})
                    self.disconnect(game_id, ws)
                    await ws.close(code=4403)
                    continue
                await self.send_state(game_id, ws, pid)
            except Exception:
                self.disconnect(game_id, ws)

    async def kick(self, game_id: str, player_id: str, code: str, message: str,
                   keep: frozenset[str] | None = None) -> None:
        """Tell every socket open as this player why it is being closed, then close it.
        With ``keep``, sockets opened with a session of one of those accounts stay."""
        for ws, pid in list(self.sockets.get(game_id, {}).items()):
            if pid != player_id or (keep is not None and self.accounts.get(ws, frozenset()) & keep):
                continue
            self.disconnect(game_id, ws)
            try:
                await ws.send_json({"type": "error", "error": {"code": code, "message": message}})
                await ws.close(code=4401)
            except Exception:
                pass

    async def drop_game(self, game_id: str, message: str) -> None:
        """Close every socket open on a game that was deleted, saying why."""
        for ws in list(self.sockets.pop(game_id, {})):
            self.accounts.pop(ws, None)
            try:
                await ws.send_json({"type": "error", "error": {"code": "game_deleted", "message": message}})
                await ws.close(code=4404)
            except Exception:
                pass

    # -- change notifications ---------------------------------------------------------

    def _on_change(self, game_id: str, entries: list[game.LogEntry]) -> None:
        # Called from whichever thread ran the request; hop onto the event loop.
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._changed, game_id, entries)

    def _on_revoke(self, game_id: str, player_id: str) -> None:
        # The sockets were opened with tokens that no longer work (the resetting device's
        # included: it reconnects with its new token).
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self.spawn, self.kick(
                game_id, player_id, "link_reset",
                "Your rejoin link was reset, so this device's copy no longer works. Open the new link to continue."))

    def _on_owner_change(self, game_id: str, player_id: str, keep: frozenset[str]) -> None:
        # The seat moved to another account: sockets of sessions without it lose the seat.
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self.spawn, self.kick(
                game_id, player_id, "seat_moved",
                "This tank was moved to another device with its rejoin link. Open the link here to move it back.",
                keep))

    def _on_delete(self, game_id: str, reason: str) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self.spawn, self.drop_game(game_id, reason))

    def _changed(self, game_id: str, entries: list[game.LogEntry]) -> None:
        self.wake.set()  # e.g. a game just started: the next due tick moved earlier
        self.spawn(self.broadcast(game_id))
        for listener in self.listeners:
            listener(game_id, entries)
        state = self.service.get(game_id)
        url = state.config.notifications.discord_webhook_url if state else None
        if state is not None and url and entries:
            lines = discord_lines(state, entries)
            if lines:
                self.spawn(post_discord(url, lines))

    async def close(self) -> None:
        for sockets in self.sockets.values():
            for ws in list(sockets):
                try:
                    await ws.close()
                except Exception:
                    pass
        for task in list(self._tasks):
            task.cancel()
