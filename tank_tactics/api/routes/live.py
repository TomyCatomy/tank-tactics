"""The live WebSocket feed."""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ...errors import ServiceError
from ..hub import Hub

router = APIRouter(tags=["live"])


@router.websocket("/ws/{game_id}")
async def live(ws: WebSocket, game_id: str) -> None:
    """Send ``{"type": "auth", "token": ..., "sessions": [...]}`` first (so the secrets
    stay out of URLs and access logs): the seat token, and the session tokens of the
    caller's accounts, as in ``X-Session``. The server then pushes ``{"type": "state",
    "state": ...}`` with the player's redacted view on every change. Errors use the
    HTTP API's codes (``unauthorized``, ``account_required``...)."""
    hub: Hub = ws.app.state.hub
    await ws.accept()
    try:
        data = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=10))
        data = data if isinstance(data, dict) else {}
        sessions = data.get("sessions")
        sessions = sessions if isinstance(sessions, list) else []
        # Sessions may have to be looked up, and an unclaimed seat claimed: not on the event loop.
        player_id, accounts = await asyncio.to_thread(hub.service.authorize, game_id, data.get("token"), sessions)
    except WebSocketDisconnect:
        return
    except (ServiceError, TimeoutError, json.JSONDecodeError) as e:
        await _refuse(ws, e)
        return

    hub.connect(game_id, ws, player_id, accounts)
    try:
        # A link reset or seat move while authorize ran missed this socket: check again now
        # that it is registered (any later one closes it through the Hub).
        hub.service.recheck(game_id, data.get("token"), player_id, accounts)
    except ServiceError as e:
        hub.disconnect(game_id, ws)
        await _refuse(ws, e)
        return
    try:
        # A finished game may have to be read from the database: not on the event loop.
        await asyncio.to_thread(hub.service.get, game_id)
        await hub.send_state(game_id, ws, player_id)
        while True:
            if await ws.receive_text() == "ping":
                await ws.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        hub.disconnect(game_id, ws)


async def _refuse(ws: WebSocket, e: Exception) -> None:
    code, msg = (e.code, e.message) if isinstance(e, ServiceError) else ("unauthorized", "Authentication failed.")
    await ws.send_json({"type": "error", "error": {"code": code, "message": msg}})
    await ws.close(code=4401)
