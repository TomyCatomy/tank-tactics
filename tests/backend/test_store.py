"""What the store writes, and when, on SQLite and (``TEST_DATABASE_URL``) Postgres."""
from __future__ import annotations

import copy
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tank_tactics import database, game
from tank_tactics.service import ServiceError
from tank_tactics.store.dropped import ConnectionDropped

from ..support import DAY, make_service, place, setup_game, unclaim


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


# -- concurrency ---------------------------------------------------------------------------


def test_games_changed_at_once_all_reach_the_database(db):
    svc, clock = make_service(db, action_rate_per_second=1000, chat_rate_per_10s=1000)
    games = [setup_game(svc, names=("Ann", "Bob")) for _ in range(4)]
    for gid, (a, b), _ in games:
        place(svc, gid, {a: (0, 0), b: (5, 5)})
        game.get_player(svc.games[gid], a).ap = 20
        svc.store.save(svc.games[gid])

    def play(item):
        gid, (a, b), _ = item
        for step in range(6):
            svc.act(gid, a, {"type": "move", "to": [(step + 1) % 2, 0]})
            svc.send_message(gid, b, None, f"{step}")
            svc.sign_in(f"sub-{gid}", "Ann")

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(play, games))
    for gid, _, _ in games:
        assert svc.store.load_game(gid) == svc.games[gid]
        assert svc.store.load_messages(gid) == svc.messages[gid]
    svc.store.close()


def test_a_slow_write_to_one_game_holds_up_no_other(db):
    if "://" not in db:
        pytest.skip("SQLite takes one writer at a time")
    svc, clock = make_service(db)
    (slow, (a, _), _), (other, (c, _), _) = (setup_game(svc, names=("Ann", "Bob")) for _ in range(2))
    admin = database.make_engine(db)
    with ThreadPoolExecutor(2) as pool:
        with admin.connect().execution_options(isolation_level="READ COMMITTED") as conn, conn.begin():
            conn.execute(text("SELECT 1 FROM games WHERE id = :id FOR UPDATE"), {"id": slow})
            blocked = pool.submit(svc.send_message, slow, a, None, "waiting")
            pool.submit(svc.send_message, other, c, None, "through").result(timeout=10)
            assert svc.user_games("nobody") == []  # reads go through too
            assert not blocked.done()
        assert blocked.result(timeout=10).text == "waiting"
    admin.dispose()
    svc.store.close()


# -- queries saved -------------------------------------------------------------------------


def _operations(store):
    """The store operations run from now on, as they happen."""
    ran, real = [], store._run

    def run(operation, *args, **kwargs):
        ran.append(operation)
        return real(operation, *args, **kwargs)

    store._run = run
    return ran


def test_a_signed_in_players_requests_ask_for_no_more_than_they_need(db):
    """Who owns a seat is known without asking the database."""
    svc, clock = make_service(db, session_ttl_days=1)
    token = svc.sign_in("sub-ann", "Ann")["token"]
    device = svc.new_device()["token"]
    user = svc.session_user(token)
    seats = [svc.create_game("Ann", sessions=[token, device]) for _ in range(3)]
    svc.session_user(device)

    ran = _operations(svc.store)
    assert svc.session_user(token).id == user.id  # remembered
    for seat in seats:
        assert svc.authenticate(seat["game_id"], seat["token"], [device, token]) == seat["player_id"]
    tokens = [seat["token"] for seat in seats]
    assert svc.seat_owners([token, device], tokens) == ["yours"] * 3
    assert svc.link_seats(user, tokens + ["not a token"]) == 0  # nothing to link
    svc.join_game(seats[0]["game_id"], "Ann's 2nd seat", sessions=[token, device])  # on the device account
    assert ran == ["save"]
    svc.store.close()


def _owners_match(svc) -> None:
    """The owners in memory are the database's."""
    assert svc.store.owner_index() == svc.seat_index._owners


def test_remembered_sessions_end_with_the_session(db):
    svc, clock = make_service(db, session_ttl_days=1)
    first = svc.sign_in("sub-ann", "Ann")["token"]
    assert svc.session_user(first).name == "Ann"
    second = svc.sign_in("sub-ann", "Anne")["token"]
    assert svc.session_user(first).name == "Anne"  # a new name shows at once

    svc.sign_out(first)
    with pytest.raises(ServiceError):
        svc.session_user(first)
    assert svc.session_user(second)
    clock.t += DAY - 1
    assert svc.session_user(second)
    clock.t += 1  # expired, however recently it was last checked
    with pytest.raises(ServiceError):
        svc.session_user(second)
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

    host = svc.create_game("Ann", {"jury": {"enabled": True}})  # with a new device account
    gid, a = host["game_id"], host["player_id"]
    bob = svc.join_game(gid, "Bob")
    b = bob["player_id"]
    c = svc.join_game(gid, "Cat")["player_id"]
    user = svc.sign_in("sub-ann", "Ann", [host["session"]])  # moves the host's seat to the account
    uid = user["user"]["id"]
    assert [g["player_id"] for g in svc.user_games(uid)] == [a]
    svc.take_seat(gid, bob["token"], [svc.new_device()["token"]])  # Bob's link, opened on another device
    old = svc.join_game(gid, "Old")
    unclaim(svc, gid, old["player_id"])
    assert svc.link_seats(svc.session_user(old["session"]), [old["token"]]) == 1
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
    assert svc.authenticate(gid, fresh["token"], [user["token"]]) == a and claimed["token"] != fresh["token"]
    _owners_match(svc)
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
