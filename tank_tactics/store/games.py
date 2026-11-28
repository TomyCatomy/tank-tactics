"""Games, their players, logs, votes, chat and seat tokens."""
from __future__ import annotations

from typing import Iterable

from sqlalchemy import delete, select

from ..game import GameState, LogEntry
from .base import StoreBase
from .mapping import action_row, copy_player, hydrate, to_message
from .records import Message
from .schema import GameRow, JuryVoteRow, MessageRow, PlayerRow, SeatTokenRow


class GameStore(StoreBase):
    # -- writes ---------------------------------------------------------------

    def save(
        self,
        state: GameState,
        new_entries: Iterable[LogEntry] = (),
        new_tokens: dict[str, str] | None = None,
        owners: dict[str, str] | None = None,
    ) -> None:
        """Write the game, all players, new log entries and the current jury votes in
        one transaction. ``new_tokens`` maps player id -> token hash for new players,
        and ``owners`` player id -> user id for new players who are signed in."""
        new_tokens, owners = new_tokens or {}, owners or {}
        with self._lock, self._sessions.begin() as session:
            game = session.get(GameRow, state.id)
            if game is None:
                game = GameRow(id=state.id, created_at=state.created_at)
                session.add(game)
            game.status = state.status
            game.config = state.config.model_dump(mode="json")
            game.started_at = state.started_at
            game.ended_at = state.ended_at
            game.winner_ids = list(state.winner_ids)
            game.end_reason = state.end_reason
            game.board_size = state.board_size
            game.last_ap_tick_at = state.last_ap_tick_at
            game.last_jury_cycle_at = state.last_jury_cycle_at
            game.jury_cycle_index = state.jury_cycle_index
            game.next_log_id = state.next_log_id

            existing = {row.id: row for row in game.players}
            rows = []
            for seq, p in enumerate(state.players):
                row = existing.get(p.id) or PlayerRow(id=p.id, token_hash=new_tokens[p.id], user_id=owners.get(p.id))
                copy_player(p, row, seq)
                rows.append(row)
            game.players = rows  # anything no longer listed is deleted (delete-orphan)
            # Actions and votes reference the game by foreign key but have no ORM
            # relationship to it, so make sure the game row exists before writing them.
            session.flush()

            session.execute(delete(JuryVoteRow).where(JuryVoteRow.game_id == state.id))
            session.add_all(action_row(state.id, e) for e in new_entries)
            session.add_all(
                JuryVoteRow(game_id=state.id, cycle_index=v.cycle_index, juror_id=v.juror_id,
                            candidate_id=v.candidate_id, ts=v.ts)
                for v in state.jury_votes
            )

    def add_message(self, game_id: str, ts: float, from_id: str, to_id: str | None, text: str) -> Message:
        with self._lock, self._sessions.begin() as session:
            row = MessageRow(game_id=game_id, ts=ts, from_id=from_id, to_id=to_id, text=text)
            session.add(row)
            session.flush()  # assigns the id
            return to_message(row)

    # -- reads ----------------------------------------------------------------

    def load_game(self, game_id: str) -> GameState | None:
        with self._lock, self._sessions() as session:
            game = session.get(GameRow, game_id)
            return None if game is None else hydrate(session, game)

    def load_all(self, statuses: Iterable[str] | None = None) -> list[GameState]:
        """Every game, or only those whose status is in ``statuses``."""
        q = select(GameRow)
        if statuses is not None:
            q = q.where(GameRow.status.in_(list(statuses)))
        with self._lock, self._sessions() as session:
            return [hydrate(session, g) for g in session.scalars(q)]

    def has_game(self, game_id: str) -> bool:
        with self._lock, self._sessions() as session:
            return session.get(GameRow, game_id) is not None

    def token_index(self) -> dict[str, tuple[str, str]]:
        """token hash -> (game id, player id), for both original and extra seat tokens."""
        with self._lock, self._sessions() as session:
            rows = session.execute(select(PlayerRow.token_hash, PlayerRow.game_id, PlayerRow.id))
            extra = session.execute(select(SeatTokenRow.token_hash, SeatTokenRow.game_id, SeatTokenRow.player_id))
            return {th: (gid, pid) for th, gid, pid in [*rows, *extra]}

    def load_messages(self, game_id: str) -> list[Message]:
        with self._lock, self._sessions() as session:
            q = select(MessageRow).where(MessageRow.game_id == game_id).order_by(MessageRow.id)
            return [to_message(r) for r in session.scalars(q)]
