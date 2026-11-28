"""Reading rows back into the game's dataclasses."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Connection
from sqlalchemy.sql import ColumnElement, Select

from ..config import GameConfig
from ..game import EventType, GameState, JuryVote, LogEntry, Player
from .records import Message
from .schema import ActionRow, GameRow, JuryVoteRow, MessageRow, PlayerRow


def load_games(conn: Connection, where: ColumnElement[bool]) -> list[GameState]:
    """The games matching ``where``, in four queries however many there are."""
    games = conn.execute(select(GameRow).where(where)).all()
    if not games:
        return []
    ids = select(GameRow.id).where(where)
    players = _by_game(conn, select(PlayerRow).where(PlayerRow.game_id.in_(ids)).order_by(PlayerRow.seq))
    actions = _by_game(conn, select(ActionRow).where(ActionRow.game_id.in_(ids)).order_by(ActionRow.id))
    votes = _by_game(conn, select(JuryVoteRow).where(JuryVoteRow.game_id.in_(ids)))
    return [_hydrate(g, players[g.id], actions[g.id], votes[g.id]) for g in games]


def _by_game(conn: Connection, query: Select[Any]) -> defaultdict[str, list[Any]]:
    out: defaultdict[str, list[Any]] = defaultdict(list)
    for row in conn.execute(query):
        out[row.game_id].append(row)
    return out


def to_message(r: Any) -> Message:
    return Message(r.id, r.game_id, r.ts, r.from_id, r.to_id, r.text)


def messages_by_game(conn: Connection, where: ColumnElement[bool]) -> dict[str, list[Message]]:
    """Chat matching ``where``, oldest first, by game."""
    rows = _by_game(conn, select(MessageRow).where(where).order_by(MessageRow.id))
    return {game_id: [to_message(r) for r in found] for game_id, found in rows.items()}


def _hydrate(g: Any, players: list[Any], actions: list[Any], votes: list[Any]) -> GameState:
    state = GameState(
        id=g.id, config=GameConfig.from_stored(g.config), created_at=g.created_at, status=g.status,  # type: ignore[arg-type]
        started_at=g.started_at, ended_at=g.ended_at, winner_ids=list(g.winner_ids), end_reason=g.end_reason,
        board_size=g.board_size, last_ap_tick_at=g.last_ap_tick_at, last_jury_cycle_at=g.last_jury_cycle_at,
        jury_cycle_index=g.jury_cycle_index, next_log_id=g.next_log_id,
    )
    state.players = [
        Player(
            id=r.id, name=r.name, color=r.color, x=r.x, y=r.y, hp=r.hp, ap=r.ap, action_range=r.action_range,
            alive=r.alive, is_host=r.is_host, died_at=r.died_at, joined_jury_at=r.joined_jury_at,
        )
        for r in players
    ]
    state.log = [
        LogEntry(
            id=r.id, ts=r.ts, event_type=EventType(r.event_type), actor_id=r.actor_id, target_id=r.target_id, amount=r.amount,
            from_xy=(r.from_xy[0], r.from_xy[1]) if r.from_xy else None,
            to_xy=(r.to_xy[0], r.to_xy[1]) if r.to_xy else None,
            details=r.details, visibility=r.visibility,  # type: ignore[arg-type]
        )
        for r in actions
    ]
    state.jury_votes = [JuryVote(v.cycle_index, v.juror_id, v.candidate_id, v.ts) for v in votes]
    return state
