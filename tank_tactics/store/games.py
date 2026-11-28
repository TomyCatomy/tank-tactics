"""Games, their players, logs, votes, chat and seat tokens."""
from __future__ import annotations

from typing import Iterable

from sqlalchemy import select, true, union_all

from ..game import GameState, LogEntry
from .base import StoreBase
from .mapping import load_games, messages_by_game
from .records import Message
from .saving import save_statements
from .schema import GameRow, MessageRow, PlayerRow, SeatTokenRow


class GameStore(StoreBase):
    # -- writes ---------------------------------------------------------------

    def save(
        self,
        state: GameState,
        new_entries: Iterable[LogEntry] = (),
        new_tokens: dict[str, str] | None = None,
        owners: dict[str, str] | None = None,
        previous: GameState | None = None,
    ) -> None:
        """Write the game, its players, new log entries and the current jury votes in
        one transaction. ``new_tokens`` maps player id -> token hash for new players,
        and ``owners`` player id -> user id for new players who are signed in. With
        ``previous``, the state as last saved, only what changed since is written."""
        self._write("save", save_statements(
            self._insert, state, previous, new_entries, new_tokens or {}, owners or {}))

    def add_message(self, game_id: str, ts: float, from_id: str, to_id: str | None, text: str) -> Message:
        row = self._insert(MessageRow).values(game_id=game_id, ts=ts, from_id=from_id, to_id=to_id, text=text)
        new_id = self._run("add_message", lambda conn: conn.execute(row.returning(MessageRow.id)).scalar_one())
        return Message(new_id, game_id, ts, from_id, to_id, text)

    # -- reads ----------------------------------------------------------------

    def load_game(self, game_id: str) -> GameState | None:
        found = self._run("load_game", lambda conn: load_games(conn, GameRow.id == game_id))
        return found[0] if found else None

    def load_all(self, statuses: Iterable[str] | None = None) -> list[GameState]:
        """Every game, or only those whose status is in ``statuses``."""
        where = true() if statuses is None else GameRow.status.in_(list(statuses))
        return self._run("load_all", lambda conn: load_games(conn, where))

    def has_game(self, game_id: str) -> bool:
        query = select(GameRow.id).where(GameRow.id == game_id)
        return self._run("has_game", lambda conn: conn.execute(query).first() is not None)

    def token_index(self) -> dict[str, tuple[str, str]]:
        """token hash -> (game id, player id), for both original and extra seat tokens."""
        query = union_all(
            select(PlayerRow.token_hash, PlayerRow.game_id, PlayerRow.id),
            select(SeatTokenRow.token_hash, SeatTokenRow.game_id, SeatTokenRow.player_id),
        )
        return self._run("token_index", lambda conn: {th: (gid, pid) for th, gid, pid in conn.execute(query)})

    def load_messages(self, game_id: str) -> list[Message]:
        where = MessageRow.game_id == game_id
        return self._run("load_messages", lambda conn: messages_by_game(conn, where)).get(game_id, [])

    def load_messages_of(self, statuses: Iterable[str]) -> dict[str, list[Message]]:
        """Chat of every game whose status is in ``statuses``, by game (silent ones omitted)."""
        where = MessageRow.game_id.in_(select(GameRow.id).where(GameRow.status.in_(list(statuses))))
        return self._run("load_messages_of", lambda conn: messages_by_game(conn, where))
