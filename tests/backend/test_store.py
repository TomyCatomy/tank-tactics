"""What the store writes, and when, on SQLite and (``TEST_DATABASE_URL``) Postgres."""
from __future__ import annotations

import copy

import pytest
from sqlalchemy.exc import IntegrityError

from tank_tactics import game

from ..support import make_service, place, setup_game


def test_a_failed_save_writes_nothing_and_the_store_keeps_working(db):
    svc, clock = make_service(db)
    gid, (a, b, c), _ = setup_game(svc)
    place(svc, gid, {a: (0, 0), b: (5, 5), c: (9, 9)})
    live = svc.games[gid]
    work = copy.deepcopy(live)
    game.get_player(work, a).x = 3
    # The log entry's id is taken, so the statement after the game and player writes fails.
    # Postgres's pipeline raises the driver's error, SQLite SQLAlchemy's wrapper of it.
    with pytest.raises(Exception) as e:
        svc.store.save(work, [work.log[0]], previous=live)
    assert isinstance(e.value, IntegrityError) or type(e.value).__name__ == "UniqueViolation"

    assert game.get_player(svc.store.load_game(gid), a).pos == (0, 0)
    svc.act(gid, a, {"type": "move", "to": [1, 0]})
    assert game.get_player(svc.store.load_game(gid), a).pos == (1, 0)
    svc.store.close()


def test_saving_only_the_changes_matches_the_database_to_memory(db):
    svc, clock = make_service(db, action_rate_per_second=100)
    host = svc.create_game("Ann", {"jury": {"enabled": True}})
    gid, a = host["game_id"], host["player_id"]
    b, c, d = (svc.join_game(gid, n)["player_id"] for n in ("Bob", "Cat", "Dee"))
    svc.remove_player(gid, a, b)  # the players after Bob move up a place
    svc.start_game(gid, a)
    svc.remove_player(gid, a, c)
    svc.vote(gid, c, d)
    svc.vote(gid, c, a)
    assert svc.store.load_game(gid) == svc.games[gid]
    svc.store.close()
