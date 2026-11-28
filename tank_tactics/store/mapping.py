"""Conversion between database rows and the game's dataclasses."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import GameConfig
from ..game import EventType, GameState, JuryVote, LogEntry, Player
from .records import Message
from .schema import ActionRow, GameRow, JuryVoteRow, MessageRow, PlayerRow


def copy_player(p: Player, row: PlayerRow, seq: int) -> None:
    row.seq = seq
    row.name, row.color = p.name, p.color
    row.x, row.y, row.hp, row.ap, row.action_range = p.x, p.y, p.hp, p.ap, p.action_range
    row.alive, row.is_host = p.alive, p.is_host
    row.died_at, row.joined_jury_at = p.died_at, p.joined_jury_at


def action_row(game_id: str, e: LogEntry) -> ActionRow:
    return ActionRow(
        game_id=game_id, id=e.id, ts=e.ts, actor_id=e.actor_id, event_type=e.event_type.value, target_id=e.target_id,
        amount=e.amount, from_xy=list(e.from_xy) if e.from_xy else None,
        to_xy=list(e.to_xy) if e.to_xy else None, details=e.details, visibility=e.visibility,
    )


def to_message(r: MessageRow) -> Message:
    return Message(r.id, r.game_id, r.ts, r.from_id, r.to_id, r.text)


def hydrate(session: Session, g: GameRow) -> GameState:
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
        for r in g.players
    ]
    actions = session.scalars(select(ActionRow).where(ActionRow.game_id == g.id).order_by(ActionRow.id))
    state.log = [
        LogEntry(
            id=r.id, ts=r.ts, event_type=EventType(r.event_type), actor_id=r.actor_id, target_id=r.target_id, amount=r.amount,
            from_xy=(r.from_xy[0], r.from_xy[1]) if r.from_xy else None,
            to_xy=(r.to_xy[0], r.to_xy[1]) if r.to_xy else None,
            details=r.details, visibility=r.visibility,  # type: ignore[arg-type]
        )
        for r in actions
    ]
    votes = session.scalars(select(JuryVoteRow).where(JuryVoteRow.game_id == g.id))
    state.jury_votes = [JuryVote(v.cycle_index, v.juror_id, v.candidate_id, v.ts) for v in votes]
    return state
