"""Database engines for the store: SQLite (a file path or ``:memory:``) or Postgres
(a ``postgresql://`` URL, such as Neon's).

On Neon, the app's traffic goes through the pooled URL (``DATABASE_URL``, host with
``-pooler``, PgBouncer in transaction mode) and schema setup goes through the direct
one (``DATABASE_URL_UNPOOLED``) when it is given.
"""
from __future__ import annotations

import os
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool


def is_url(target: str) -> bool:
    return "://" in target


def make_engine(target: str, **connect_args: Any) -> Engine:
    """An engine for a SQLite path or a database URL. Errors never quote the bound
    values (tokens, names, chat text), as they end up in logs and traces."""
    if is_url(target):
        return _postgres_engine(target, **connect_args)
    if target == ":memory:":
        # One shared connection, or each session would see its own empty database.
        engine = create_engine("sqlite://", poolclass=StaticPool, hide_parameters=True,
                               connect_args={"check_same_thread": False})
    else:
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        engine = create_engine(f"sqlite:///{os.path.abspath(target)}", hide_parameters=True,
                               connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn: Any, _record: Any) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return engine


def _postgres_engine(url: str, **connect_args: Any) -> Engine:
    # SQLAlchemy's default Postgres driver is psycopg2; use psycopg 3.
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url.removeprefix(prefix)
    # psycopg prepares statements it runs often; behind PgBouncer in transaction mode
    # a prepared statement may land on another server connection, so never prepare.
    connect_args.setdefault("prepare_threshold", None)
    # TCP keepalives notice a connection that died without a word, instead of a query
    # waiting on it indefinitely.
    for name, setting in (("connect_timeout", 15), ("keepalives", 1), ("keepalives_idle", 30),
                          ("keepalives_interval", 10), ("keepalives_count", 3), ("tcp_user_timeout", 15_000)):
        connect_args.setdefault(name, setting)
    return create_engine(
        url,
        connect_args=connect_args,
        # No implicit transactions: the store sends BEGIN and COMMIT itself where it needs them.
        isolation_level="AUTOCOMMIT",
        use_native_hstore=False,  # unused, and looking it up costs a round trip per connection
        # No pool_pre_ping: it is a round trip before every operation. Neon drops idle
        # connections when its compute suspends; the store retries on a new one.
        pool_recycle=1800,  # a reconnect costs several round trips, so not often
        pool_use_lifo=True,  # reuse the warmest connection and let spare ones age out
        pool_size=10,  # requests for different games use the database at the same time
        max_overflow=5,
        hide_parameters=True,
    )

