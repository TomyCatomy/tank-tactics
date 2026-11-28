"""What the store writes, and when, on SQLite and (``TEST_DATABASE_URL``) Postgres."""
from __future__ import annotations

import copy

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tank_tactics import database, game
from tank_tactics.store.dropped import ConnectionDropped

from ..support import make_service, place, setup_game


def test_a_failed_save_writes_nothing_and_the_store_keeps_working(db):
    svc, clock = make_service(db)
    gid, (a, b, c), _ = setup_game(svc)
    place(svc, gid, {a: (0, 0), b: (5, 5), c: (9, 9)})
    live = svc.games[gid]
    work = copy.deepcopy(live)
    game.get_player(work, a).x = 3
    # On Postgres, fail on one of the pool's spare connections, which it closes on return:
    # that must not pass for a dropped one, as a retry would forgive the taken log id.
    spares = [svc.store.engine.connect() for _ in range(svc.store.engine.pool.size())] if "://" in db else []
    # The log entry's id is taken, so the statement after the game and player writes fails.
    # Postgres's pipeline raises the driver's error, SQLite SQLAlchemy's wrapper of it.
    with pytest.raises(Exception) as e:
        svc.store.save(work, [work.log[0]], previous=live)
    assert isinstance(e.value, IntegrityError) or type(e.value).__name__ == "UniqueViolation"

    for spare in spares:
        spare.close()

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


# -- dropped connections -------------------------------------------------------------------


def _lose_first_replies(store):
    """Every operation's first try does its work and then looks dropped, as when the
    connection goes between the commit and its reply."""
    real = store._once

    def once(work, retry_if_dropped):
        result = real(work, retry_if_dropped)
        if retry_if_dropped:
            raise ConnectionDropped
        return result

    store._once = once


def test_writes_run_twice_apply_once(db):
    svc, clock = make_service(db, action_rate_per_second=100)
    _lose_first_replies(svc.store)

    user = svc.sign_in("sub-ann", "Ann")
    uid = user["user"]["id"]
    host = svc.create_game("Ann", {"jury": {"enabled": True}})
    gid, a = host["game_id"], host["player_id"]
    b = svc.join_game(gid, "Bob")["player_id"]
    c = svc.join_game(gid, "Cat")["player_id"]
    assert svc.link_seats(uid, [host["token"]]) == 1
    claimed = svc.claim_seat(gid, uid)
    svc.start_game(gid, a)
    svc.remove_player(gid, a, c)
    svc.vote(gid, c, b)
    svc.send_message(gid, a, None, "once")
    fresh = svc.reset_seat_token(gid, a)

    assert svc.session_user(user["token"]).id == uid
    assert svc.store.load_game(gid) == svc.games[gid]
    assert [m.text for m in svc.store.load_messages(gid)] == ["once"]
    assert svc.store.token_index(gid) == svc.tokens
    assert svc.authenticate(gid, fresh["token"]) == a and claimed["token"] != fresh["token"]
    svc.store.close()


def test_a_write_with_an_unknown_outcome_is_read_back(db):
    svc, clock = make_service(db, action_rate_per_second=100)
    gid, (a, b, c), _ = setup_game(svc)
    place(svc, gid, {a: (0, 0), b: (5, 5), c: (9, 9)})
    real = svc.store.save

    def committed_but_failed(*args, **kwargs):
        real(*args, **kwargs)
        raise OSError("connection lost, twice")

    svc.store.save = committed_but_failed
    with pytest.raises(OSError):
        svc.act(gid, a, {"type": "move", "to": [1, 0]})
    assert game.get_player(svc.games[gid], a).pos == (0, 0)  # memory only follows a known commit
    svc.store.save = real

    # The next change starts from what the database has: the move, and its AP spent.
    svc.send_message(gid, a, None, "did that work?")
    assert game.get_player(svc.games[gid], a).pos == (1, 0)
    assert svc.games[gid] == svc.store.load_game(gid)
    svc.store.close()


def test_a_connection_the_server_dropped_is_replaced(db):
    if "://" not in db:
        pytest.skip("SQLite has no connection to lose")
    svc, clock = make_service(db, action_rate_per_second=100)
    gid, (a, b, c), _ = setup_game(svc)
    place(svc, gid, {a: (0, 0), b: (5, 5), c: (9, 9)})
    admin = database.make_engine(db)

    def drop():
        with svc.store.engine.connect() as conn:  # the pool hands out this one next
            pid = conn.execute(text("SELECT pg_backend_pid()")).scalar_one()
        with admin.connect() as conn:
            conn.execute(text("SELECT pg_terminate_backend(:pid, 5000)"), {"pid": pid})

    drop()
    svc.act(gid, a, {"type": "move", "to": [1, 0]})  # a pipelined write
    drop()
    svc.send_message(gid, a, None, "still here")  # a single statement
    drop()
    assert game.get_player(svc.store.load_game(gid), a).pos == (1, 0)
    assert [m.text for m in svc.store.load_messages(gid)] == ["still here"]
    admin.dispose()
    svc.store.close()
