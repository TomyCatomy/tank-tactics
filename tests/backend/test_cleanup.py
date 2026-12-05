"""Dead game cleanup: lobbies that don't start in time and games no one plays are deleted (NOTES.md 47-48)."""
from __future__ import annotations

import pytest
from sqlalchemy import func, select

from tank_tactics.service import ServiceError
from tank_tactics.store.schema import ActionRow, GameRow, MessageRow, PlayerRow, SeatTokenRow

from ..support import DAY, make_service, place, sessions_of, setup_game, ws_auth

MAX_AGE = 14 * DAY


def _rows(svc, gid):
    """How many rows each of the game's tables holds for it."""
    tables = {GameRow: GameRow.id, PlayerRow: PlayerRow.game_id, ActionRow: ActionRow.game_id,
              MessageRow: MessageRow.game_id, SeatTokenRow: SeatTokenRow.game_id}
    with svc.store.engine.connect() as conn:
        return {t.__tablename__: conn.execute(select(func.count()).where(c == gid)).scalar_one()
                for t, c in tables.items()}


def _joined_lobby(svc):
    host = svc.create_game("Ann")
    gid = host["game_id"]
    bob = svc.join_game(gid, "Bob")
    svc.send_message(gid, bob["player_id"], None, "anyone here?")
    return gid, host, bob


def test_lobby_is_deleted_once_it_is_too_old(db):
    svc, clock = make_service(db)
    gid, host, bob = _joined_lobby(svc)
    user = svc.session_users(sessions_of(bob))[0]
    assert _rows(svc, gid)["messages"] == 1

    clock.t += MAX_AGE - 1
    svc.tick()
    assert svc.get(gid) is not None

    clock.t += 1
    svc.tick()
    assert svc.get(gid) is None and gid not in svc.games and gid not in svc.messages
    assert all(n == 0 for n in _rows(svc, gid).values())
    assert svc.store.user_seats(user.id) == []
    assert not svc.seat_index.known(gid, bob["player_id"])
    for p in (host, bob):
        with pytest.raises(ServiceError) as e:
            svc.authenticate(gid, p["token"], sessions_of(p))
        assert e.value.status == 401
    with pytest.raises(ServiceError) as e:
        svc.join_game(gid, "Cat")
    assert e.value.code == "not_found"
    assert svc.create_game("Dan")["game_id"] != gid  # the id isn't handed out again


def test_started_and_closed_games_are_kept(db):
    svc, clock = make_service(db)
    active, _, _ = setup_game(svc)
    host = svc.create_game("Ann")
    svc.close_game(host["game_id"], host["player_id"])
    stale, _, _ = _joined_lobby(svc)
    clock.t += 30 * DAY
    assert svc.delete_stale_games() == [stale]
    assert svc.get(active).status == "active"
    assert svc.get(host["game_id"]).status == "closed"


def test_stale_lobbies_are_deleted_on_the_first_pass_after_a_restart(db):
    svc, clock = make_service(db)
    gid, _, _ = _joined_lobby(svc)
    svc.store.close()
    clock.t += MAX_AGE + 5
    svc2, _ = make_service(db, clock)
    assert gid in svc2.games
    svc2.tick()
    assert svc2.get(gid) is None
    svc2.store.close()
    svc3, _ = make_service(db, clock)
    assert svc3.get(gid) is None


def test_age_limit_is_a_server_setting():
    svc, clock = make_service(lobby_max_age_days=0.5)
    gid, _, _ = _joined_lobby(svc)
    clock.t += DAY / 2
    svc.tick()
    assert svc.get(gid) is None

    keep, clock = make_service(lobby_max_age_days=0, idle_game_max_cycles=0)  # 0: never
    gid, _, _ = _joined_lobby(keep)
    clock.t += 1000 * DAY
    active, _, _ = setup_game(keep)
    clock.t += 1000 * DAY
    keep.tick()
    assert keep.get(gid).status == "lobby" and keep.get(active).status == "active"


def test_open_sockets_are_told_and_closed(api):
    client, svc, clock = api
    host = client.post("/api/games", json={"name": "Ann"}).json()
    with client.websocket_connect(f"/ws/{host['game_id']}") as ws:
        ws.send_json(ws_auth(host))
        assert ws.receive_json()["type"] == "state"
        clock.t += MAX_AGE
        svc.tick()
        msg = ws.receive_json()
        while msg["type"] == "state":
            msg = ws.receive_json()
        assert msg["error"]["code"] == "game_deleted"
        assert "14 days" in msg["error"]["message"]
    assert client.get(f"/api/games/{host['game_id']}").status_code == 404


def test_game_no_one_plays_is_deleted_after_the_idle_ticks(db):
    svc, clock = make_service(db, idle_game_max_cycles=3)  # BASE_RULES: one AP tick a day
    gid, (a, b, c), _ = setup_game(svc)
    place(svc, gid, {a: (0, 0), b: (5, 5), c: (9, 9)})
    clock.t += 2 * DAY
    svc.tick()
    svc.act(gid, a, {"type": "move", "to": [1, 0]})  # resets the count
    clock.t += 2 * DAY
    svc.tick()
    svc.send_message(gid, b, None, "chat isn't playing")
    assert svc.get(gid).status == "active"  # 2 idle ticks
    clock.t += DAY
    svc.tick()
    assert svc.get(gid) is None
    assert all(n == 0 for n in _rows(svc, gid).values())


def test_idle_count_survives_a_restart(db):
    svc, clock = make_service(db, idle_game_max_cycles=3)
    gid, _, _ = setup_game(svc)
    svc.store.close()
    clock.t += 3 * DAY + 5  # down through all three ticks: the catch-up pass applies, then deletes
    svc2, _ = make_service(db, clock, idle_game_max_cycles=3)
    svc2.tick()
    assert svc2.get(gid) is None



def test_ticks_logged_together_after_downtime_all_count():
    # A per-minute schedule and two hours down: catch-up logs the 120 missed ticks as one
    # entry (NOTES.md 18), but they are 120 idle ticks, past the limit.
    svc, clock = make_service(idle_game_max_cycles=100)
    gid, _, _ = setup_game(svc, config={"ap": {"rrule": "FREQ=MINUTELY"}})
    clock.t += 120 * 60
    svc.tick()
    assert svc.get(gid) is None
