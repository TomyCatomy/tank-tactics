"""The database tables."""
from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, ForeignKey, Index
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    # none_as_null: store Python None as SQL NULL, not the JSON text 'null'.
    type_annotation_map = {dict[str, Any]: JSON(none_as_null=True), list[Any]: JSON(none_as_null=True)}


class GameRow(Base):
    __tablename__ = "games"

    id: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[str]
    config: Mapped[dict[str, Any]]
    created_at: Mapped[float]
    started_at: Mapped[float | None]
    ended_at: Mapped[float | None]
    winner_ids: Mapped[list[Any]] = mapped_column(default=list)
    end_reason: Mapped[str | None]
    board_size: Mapped[int]
    last_ap_tick_at: Mapped[float | None]
    last_jury_cycle_at: Mapped[float | None]
    jury_cycle_index: Mapped[int] = mapped_column(default=0)
    next_log_id: Mapped[int] = mapped_column(default=1)

    # Players removed from a lobby disappear from this list and are deleted.
    players: Mapped[list[PlayerRow]] = relationship(
        order_by="PlayerRow.seq", cascade="all, delete-orphan", lazy="selectin"
    )


class PlayerRow(Base):
    __tablename__ = "players"
    # One seat per account per game. NULLs (anonymous players) never collide.
    __table_args__ = (Index("players_game_user", "game_id", "user_id", unique=True),)

    id: Mapped[str] = mapped_column(primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), index=True)
    seq: Mapped[int]  # join order
    name: Mapped[str]
    color: Mapped[str]
    x: Mapped[int]
    y: Mapped[int]
    hp: Mapped[int]
    ap: Mapped[int]
    action_range: Mapped[int]
    alive: Mapped[bool]
    is_host: Mapped[bool]
    died_at: Mapped[float | None]
    joined_jury_at: Mapped[float | None]
    token_hash: Mapped[str] = mapped_column(unique=True)  # SHA-256 of the player's secret token
    # The signed-in account that owns this seat, if any. Never part of a game view.
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)


class SeatTokenRow(Base):
    """Extra tokens for a seat, issued when a signed-in user opens it on another device.
    Deleted with the player (removed from a lobby) by the database's ON DELETE CASCADE."""

    __tablename__ = "seat_tokens"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), index=True)
    game_id: Mapped[str]
    created_at: Mapped[float]


class UserRow(Base):
    """An account from "Sign in with Google". Only the stable Google subject id and a
    display name are kept; no email address or other profile data is stored."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(primary_key=True)
    google_sub: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    created_at: Mapped[float]


class AuthSessionRow(Base):
    __tablename__ = "auth_sessions"

    token_hash: Mapped[str] = mapped_column(primary_key=True)  # SHA-256 of the session token
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[float]
    expires_at: Mapped[float]


class ActionRow(Base):
    """The immutable action log. Rows are only ever inserted."""

    __tablename__ = "actions"

    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), primary_key=True)
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[float]
    actor_id: Mapped[str | None]
    event_type: Mapped[str]
    target_id: Mapped[str | None]
    amount: Mapped[int | None]
    from_xy: Mapped[list[Any] | None]
    to_xy: Mapped[list[Any] | None]
    details: Mapped[dict[str, Any]]
    visibility: Mapped[str]


class JuryVoteRow(Base):
    __tablename__ = "jury_votes"

    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), primary_key=True)
    cycle_index: Mapped[int] = mapped_column(primary_key=True)
    juror_id: Mapped[str] = mapped_column(primary_key=True)
    candidate_id: Mapped[str]
    ts: Mapped[float]


class MessageRow(Base):
    __tablename__ = "messages"
    __table_args__ = (Index("messages_game", "game_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"))
    ts: Mapped[float]
    from_id: Mapped[str]
    to_id: Mapped[str | None]
    text: Mapped[str]
