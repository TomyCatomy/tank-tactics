"""How the store talks to the database, keeping round trips few: against a database in
another region (Neon) they are what a request mostly waits for.

Postgres connections are in autocommit mode (``database.py``), so a read or a single
write is one round trip, with no BEGIN or COMMIT of its own. A write of several
statements goes as one pipeline, BEGIN to COMMIT, which is one round trip too.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Callable, Iterator, Sequence, TypeVar

from opentelemetry import trace
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.sql import Executable

from .schema import Base

T = TypeVar("T")


class StoreBase:
    # Set by telemetry (``telemetry/db.py``); records nothing until then.
    tracer: trace.Tracer = trace.NoOpTracer()

    def __init__(self, engine: Engine, schema_engine: Engine | None = None):
        """A store on ``engine`` (see ``database.make_engine``), which it disposes on
        ``close``. Missing tables are created through ``schema_engine`` when given
        (Neon's direct, unpooled URL); the caller keeps ownership of that one."""
        self._engine = engine
        self._postgres = engine.dialect.name == "postgresql"
        # ``insert`` with ``on_conflict_do_update`` / ``do_nothing``.
        self._insert = postgresql.insert if self._postgres else sqlite.insert
        _create_tables(schema_engine or engine)
        # SQLite allows one writer; serialising here also makes the in-memory
        # database (a single shared connection) safe to use from several threads,
        # and keeps writes to a game in commit order on Postgres too.
        self._lock = threading.Lock()

    @property
    def engine(self) -> Engine:
        return self._engine

    @contextmanager
    def _connect(self, operation: str) -> Iterator[Connection]:
        """A connection for one store operation, traced as one span from waiting for it
        to the end of the work. The span holds only the operation's name and, on
        failure, the error's type: never SQL, values or error messages."""
        with self.tracer.start_as_current_span(
            f"db {operation}", kind=trace.SpanKind.CLIENT, record_exception=False, set_status_on_exception=False,
            attributes={"db.system": self._engine.dialect.name, "db.operation.name": operation},
        ) as span:
            try:
                with self._lock, self._engine.connect() as conn:
                    yield conn
            except Exception as e:
                span.set_status(trace.StatusCode.ERROR, type(e).__name__)
                raise

    def _run(self, operation: str, work: Callable[[Connection], T]) -> T:
        """Reads, or a single writing statement (which is atomic by itself)."""
        with self._connect(operation) as conn, conn.begin():  # on Postgres, begin sends nothing
            return work(conn)

    def _write(self, operation: str, statements: Sequence[Executable]) -> None:
        """Run ``statements`` in one transaction. None of their results can be read."""
        with self._connect(operation) as conn, conn.begin():
            if not self._postgres:
                for statement in statements:
                    conn.execute(statement)
                return
            driver = conn.connection.driver_connection
            assert driver is not None
            # Everything is sent at once. After an error the server skips the rest, COMMIT
            # included, the error is raised here and the pool rolls the transaction back.
            with driver.pipeline():
                conn.exec_driver_sql("BEGIN")
                for statement in statements:
                    conn.execute(statement)
                conn.exec_driver_sql("COMMIT")

    def close(self) -> None:
        self._engine.dispose()


def _create_tables(engine: Engine) -> None:
    """Create missing tables and indexes, all or none."""
    with engine.connect() as conn:
        if engine.dialect.name == "postgresql":
            conn = conn.execution_options(isolation_level="READ COMMITTED")  # not autocommit
        with conn.begin():
            Base.metadata.create_all(conn)
