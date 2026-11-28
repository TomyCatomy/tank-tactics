"""The engine the store's queries run on."""
from __future__ import annotations

import threading

from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from .schema import Base


class StoreBase:
    def __init__(self, engine: Engine, schema_engine: Engine | None = None):
        """A store on ``engine`` (see ``database.make_engine``), which it disposes on
        ``close``. Missing tables are created through ``schema_engine`` when given
        (Neon's direct, unpooled URL); the caller keeps ownership of that one."""
        self._engine = engine
        Base.metadata.create_all(schema_engine or engine)
        self._sessions = sessionmaker(self._engine)
        # SQLite allows one writer; serialising here also makes the in-memory
        # database (a single shared connection) safe to use from several threads,
        # and keeps writes to a game in commit order on Postgres too.
        self._lock = threading.Lock()

    @property
    def engine(self) -> Engine:
        return self._engine

    def close(self) -> None:
        self._engine.dispose()
