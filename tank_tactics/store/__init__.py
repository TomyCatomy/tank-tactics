"""Persistence via SQLAlchemy (tables declared 2.0-style, queried with Core), on SQLite or Postgres (see ``database``).

The server keeps game states in memory and writes every change through to the
database in one transaction. On boot it loads the live games (lobby/active) back,
and the scheduler then catches up any missed ticks; finished and closed games stay
on disk and are read on demand.
"""
from __future__ import annotations

from .accounts import AccountStore
from .games import GameStore
from .records import Message, Owner, Seat, User, hash_token
from .seats import SeatStore


class Store(GameStore, AccountStore, SeatStore):
    """Everything the service reads and writes."""


__all__ = ["Message", "Owner", "Seat", "Store", "User", "hash_token"]
