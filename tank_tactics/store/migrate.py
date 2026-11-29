"""Bringing a database made by an older version up to the current tables.

``create_all`` only adds missing tables and indexes, so changes to existing ones
are made here, on boot, before it runs. Each step checks first, so running them
again is harmless.

- Device accounts (users with no Google subject): ``users.google_sub`` may be NULL.
- A device account may hold several seats in a game (debug local seats), so the old
  unique index on ``players (game_id, user_id)`` goes. The service keeps a Google
  account to one seat per game.
"""
from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.schema import CreateTable

from .schema import UserRow


def migrate(engine: Engine) -> None:
    with engine.connect() as conn:
        if not inspect(conn).has_table("users"):
            return  # a new database: create_all makes everything as it is now
        strict = not next(c for c in inspect(conn).get_columns("users") if c["name"] == "google_sub")["nullable"]
    if engine.dialect.name == "postgresql":
        with engine.connect() as conn:
            conn = conn.execution_options(isolation_level="READ COMMITTED")
            with conn.begin():
                if strict:
                    conn.execute(text("ALTER TABLE users ALTER COLUMN google_sub DROP NOT NULL"))
                conn.execute(text("DROP INDEX IF EXISTS players_game_user"))
        return
    if strict:
        _rebuild_sqlite_users(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP INDEX IF EXISTS players_game_user"))


def _rebuild_sqlite_users(engine: Engine) -> None:
    """SQLite can't drop a NOT NULL constraint: copy the table into a new one. Foreign
    keys must be off meanwhile (they can't be switched inside a transaction), or
    dropping the old table would break the seats and sessions that point at it."""
    table = UserRow.__table__
    ddl = str(CreateTable(table).compile(dialect=engine.dialect)).replace("CREATE TABLE users", "CREATE TABLE users_new", 1)
    columns = ", ".join(c.name for c in table.columns)
    raw = engine.raw_connection()
    try:
        db = raw.driver_connection
        db.execute("PRAGMA foreign_keys=OFF")
        db.executescript(f"""
            BEGIN;
            {ddl};
            INSERT INTO users_new ({columns}) SELECT {columns} FROM users;
            DROP TABLE users;
            ALTER TABLE users_new RENAME TO users;
            COMMIT;
        """)
        db.execute("PRAGMA foreign_keys=ON")
    finally:
        raw.close()

