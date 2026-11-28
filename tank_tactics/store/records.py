"""The plain records the store hands out, and how tokens are stored."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass
class Message:
    id: int
    game_id: str
    ts: float
    from_id: str
    to_id: str | None  # None = public channel
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "ts": self.ts, "from_id": self.from_id, "to_id": self.to_id, "text": self.text}


@dataclass
class User:
    id: str
    name: str


@dataclass
class Seat:
    """A user's seat in one game, for the "your games" list."""

    game_id: str
    player_id: str
    name: str
    status: str
    is_host: bool
    created_at: float
    lobby_name: str | None
