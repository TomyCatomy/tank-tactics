"""The statements that save a game: only what changed since the last saved state."""
from __future__ import annotations

from typing import Any, Callable, Iterable

from sqlalchemy import delete, update
from sqlalchemy.sql import Executable

from ..game import GameState, LogEntry, Player
from .schema import ActionRow, GameRow, JuryVoteRow, PlayerRow


def save_statements(
    insert: Callable[..., Any],
    state: GameState,
    previous: GameState | None,
    new_entries: Iterable[LogEntry],
    new_tokens: dict[str, str],
    owners: dict[str, str],
    replay: bool = False,
) -> list[Executable]:
    """``previous`` is the state as the database has it, or None to write everything
    (a new game). ``insert`` is the dialect's. With ``replay`` the statements may
    follow an identical save that already committed."""
    values = _game_values(state)
    out: list[Executable] = [
        insert(GameRow).values(id=state.id, created_at=state.created_at, **values)
        .on_conflict_do_update(index_elements=[GameRow.id], set_=values)
    ]
    out += _player_statements(insert, state, previous, new_tokens, owners)
    entries = [_action_values(state.id, e) for e in new_entries]
    if entries:
        log_insert = insert(ActionRow).values(entries)
        # Elsewhere a taken log id is an error: the log is never rewritten.
        out.append(log_insert.on_conflict_do_nothing() if replay else log_insert)
    if previous is None or previous.jury_votes != state.jury_votes:
        out.append(delete(JuryVoteRow).where(JuryVoteRow.game_id == state.id))
        if state.jury_votes:
            out.append(insert(JuryVoteRow).values([
                {"game_id": state.id, "cycle_index": v.cycle_index, "juror_id": v.juror_id,
                 "candidate_id": v.candidate_id, "ts": v.ts}
                for v in state.jury_votes
            ]))
    return out


def _player_statements(
    insert: Callable[..., Any], state: GameState, previous: GameState | None,
    new_tokens: dict[str, str], owners: dict[str, str],
) -> list[Executable]:
    """``token_hash`` and ``user_id`` are only written when a player is added; later
    changes to them are the account store's."""
    old = {p.id: (seq, p) for seq, p in enumerate(previous.players)} if previous else {}
    ids = [p.id for p in state.players]
    out: list[Executable] = []
    # Players no longer listed left the lobby (their seat tokens go with them).
    gone = set(old) - set(ids)
    if previous is None:
        out.append(delete(PlayerRow).where(PlayerRow.game_id == state.id, PlayerRow.id.not_in(ids)))
    elif gone:
        out.append(delete(PlayerRow).where(PlayerRow.id.in_(sorted(gone))))
    for seq, p in enumerate(state.players):
        values = _player_values(p, seq)
        if p.id in new_tokens:
            row = insert(PlayerRow).values(id=p.id, game_id=state.id, token_hash=new_tokens[p.id],
                                           user_id=owners.get(p.id), **values)
            out.append(row.on_conflict_do_update(index_elements=[PlayerRow.id], set_=values))
        elif previous is not None and p.id not in old:
            raise KeyError(f"new player {p.id} has no token")
        elif old.get(p.id) != (seq, p):
            out.append(update(PlayerRow).where(PlayerRow.id == p.id).values(**values))
    return out


def _game_values(s: GameState) -> dict[str, Any]:
    return {
        "status": s.status, "config": s.config.model_dump(mode="json"), "started_at": s.started_at,
        "ended_at": s.ended_at, "winner_ids": list(s.winner_ids), "end_reason": s.end_reason,
        "board_size": s.board_size, "last_ap_tick_at": s.last_ap_tick_at,
        "last_jury_cycle_at": s.last_jury_cycle_at, "jury_cycle_index": s.jury_cycle_index,
        "next_log_id": s.next_log_id,
    }


def _player_values(p: Player, seq: int) -> dict[str, Any]:
    return {
        "seq": seq, "name": p.name, "color": p.color, "x": p.x, "y": p.y, "hp": p.hp, "ap": p.ap,
        "action_range": p.action_range, "alive": p.alive, "is_host": p.is_host, "died_at": p.died_at,
        "joined_jury_at": p.joined_jury_at,
    }


def _action_values(game_id: str, e: LogEntry) -> dict[str, Any]:
    return {
        "game_id": game_id, "id": e.id, "ts": e.ts, "actor_id": e.actor_id, "event_type": e.event_type.value,
        "target_id": e.target_id, "amount": e.amount, "from_xy": list(e.from_xy) if e.from_xy else None,
        "to_xy": list(e.to_xy) if e.to_xy else None, "details": e.details, "visibility": e.visibility,
    }
