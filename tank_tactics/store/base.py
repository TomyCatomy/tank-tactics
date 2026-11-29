"""How the store talks to the database, keeping round trips few: against a database in
another region (Neon) they are what a request mostly waits for.

Postgres connections are in autocommit mode (``database.py``), so a read or a single
write is one round trip, with no BEGIN or COMMIT of its own. A write of several
statements goes as one pipeline, BEGIN to COMMIT, which is one round trip too.

Connections are not checked before use, which would cost a round trip every time.
Instead, when one turns out to have been dropped (Neon closes them when its compute
suspends), the pool is emptied and the operation runs once more on a new one. The
drop can come after the commit and before its reply, so every write must be safe to
run twice: either it is by nature, or it passes a ``replay`` version that is.

On Postgres, operations run concurrently. The order that matters, that of the changes
to one game, is kept by the service, which holds the game's mutex across each of them.
"""
from __future__ import annotations

import logging
import threading
from contextlib import nullcontext
from typing import Callable, Sequence, TypeVar

from opentelemetry import trace
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.sql import Executable

from .dropped import ConnectionDropped, is_dropped
from .migrate import migrate
from .schema import Base

T = TypeVar("T")
Work = Callable[[Connection], T]
log = logging.getLogger("tank_tactics")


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
        # SQLite allows one writer; serialising also makes the in-memory database (a
        # single shared connection) safe to use from several threads.
        self._serialised = nullcontext() if self._postgres else threading.Lock()

    @property
    def engine(self) -> Engine:
        return self._engine

    def _run(self, operation: str, work: Work[T], replay: Work[T] | None = None) -> T:
        """Reads, or a single writing statement (which is atomic by itself). ``replay``
        runs instead of ``work`` on the second try, if ``work`` can't simply run again.

        The operation is traced as one span, from waiting for a connection to the end of
        the work. The span holds only the operation's name, whether it was retried and,
        on failure, the error's type: never SQL, values or error messages."""
        with self.tracer.start_as_current_span(
            f"db {operation}", kind=trace.SpanKind.CLIENT, record_exception=False, set_status_on_exception=False,
            attributes={"db.system": self._engine.dialect.name, "db.operation.name": operation},
        ) as span:
            try:
                try:
                    return self._once(work, retry_if_dropped=True)
                except ConnectionDropped:
                    log.warning("database connection dropped during %s; retrying on a new one", operation)
                    span.set_attribute("db.retried", True)
                    self._engine.dispose()  # the other idle connections are most likely gone too
                    return self._once(replay or work, retry_if_dropped=False)
            except Exception as e:
                span.set_status(trace.StatusCode.ERROR, type(e).__name__)
                raise

    def _once(self, work: Work[T], retry_if_dropped: bool) -> T:
        with self._serialised, self._engine.connect() as conn:
            driver = conn.connection.driver_connection
            try:
                with conn.begin():  # on Postgres, this sends nothing
                    return work(conn)
            except Exception as e:
                # Asked while we still hold the connection: the pool closes spare ones
                # when they are returned.
                if retry_if_dropped and is_dropped(driver, e):
                    conn.invalidate()
                    raise ConnectionDropped from e
                raise

    def _write(self, operation: str, statements: Callable[[bool], Sequence[Executable]]) -> None:
        """Run ``statements(replay)`` in one transaction. None of their results can be read."""

        def work(conn: Connection, replay: bool) -> None:
            if not self._postgres:
                for statement in statements(replay):
                    conn.execute(statement)
                return
            driver = conn.connection.driver_connection
            assert driver is not None
            # Everything is sent at once. After an error the server skips the rest, COMMIT
            # included, the error is raised here and the pool rolls the transaction back.
            with driver.pipeline():
                conn.exec_driver_sql("BEGIN")
                for statement in statements(replay):
                    conn.execute(statement)
                conn.exec_driver_sql("COMMIT")

        self._run(operation, lambda c: work(c, False), replay=lambda c: work(c, True))

    def close(self) -> None:
        self._engine.dispose()


def _create_tables(engine: Engine) -> None:
    """Bring older tables up to date, then create missing tables and indexes, all or none."""
    migrate(engine)
    with engine.connect() as conn:
        if engine.dialect.name == "postgresql":
            conn = conn.execution_options(isolation_level="READ COMMITTED")  # not autocommit
        with conn.begin():
            Base.metadata.create_all(conn)
