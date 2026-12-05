"""Database client telemetry from OpenTelemetry's SQLAlchemy instrumentation.

Every query the store runs becomes a client span (``db.system`` ``postgresql`` on Neon or
``sqlite``, the server address, database name and the SQL text). The SQL is the
statement with placeholders, since the store only binds parameters, so no values
(tokens, names, chat text) are recorded, and the redacting exporter masks anything
secret-looking anyway. The pool's idle / used gauge shows whether Neon connections are
running out (``db.client.connection.count`` from instrumentation 0.67 on,
``db.client.connections.usage`` before). Instrumenting it here, rather than the
psycopg driver, covers both backends and the pool.

The store adds a ``db <operation>`` span around each of its operations (see
``store/base.py``), so a whole transaction and its waits can be timed. On Postgres a
write of several statements is sent as one pipeline, so its statement spans only time
the sending; the wait is in the operation's span.
"""
from __future__ import annotations

from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import NoOpTracer

from ..store import Store


class DatabaseTelemetry:
    """Instruments ``store`` and its engine until ``stop`` (the instrumentor is a process-wide singleton)."""

    def __init__(self, store: Store, tracer_provider: TracerProvider, meter_provider: MeterProvider):
        self._store = store
        store.tracer = tracer_provider.get_tracer("tank_tactics.store")
        self._instrumentor = SQLAlchemyInstrumentor()
        # It declares SQLAlchemy < 2.1 but only uses the engine event API, which 2.1 keeps;
        # test_telemetry.py checks the spans and metrics still arrive.
        self._instrumentor.instrument(
            engine=store.engine, tracer_provider=tracer_provider, meter_provider=meter_provider, skip_dep_check=True
        )

    def stop(self) -> None:
        self._store.tracer = NoOpTracer()
        self._instrumentor.uninstrument()
