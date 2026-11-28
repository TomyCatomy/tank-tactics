"""The engine the store's queries run on."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Iterator

from opentelemetry import trace
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .schema import Base


class StoreBase:
    # Set by telemetry (``telemetry/db.py``); records nothing until then.
    tracer: trace.Tracer = trace.NoOpTracer()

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

    @contextmanager
    def _session(self, operation: str, write: bool = False) -> Iterator[Session]:
        """A session for one store operation, traced as one span from waiting for the
        connection to the end of the transaction. The span holds only the operation's
        name and, on failure, the error's type: never SQL, values or error messages."""
        with self.tracer.start_as_current_span(
            f"db {operation}", kind=trace.SpanKind.CLIENT, record_exception=False, set_status_on_exception=False,
            attributes={"db.system": self._engine.dialect.name, "db.operation.name": operation},
        ) as span:
            try:
                with self._lock, (self._sessions.begin() if write else self._sessions()) as session:
                    yield session
            except Exception as e:
                span.set_status(trace.StatusCode.ERROR, type(e).__name__)
                raise

    def close(self) -> None:
        self._engine.dispose()
