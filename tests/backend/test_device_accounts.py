"""Device accounts and seat ownership: a seat token only works with a session of the
account that owns the seat (NOTES.md 42-46)."""
from __future__ import annotations

import pytest
from sqlalchemy import inspect, text
from starlette.websockets import WebSocketDisconnect

from tank_tactics import database
from tank_tactics.service import ServiceError
from tank_tactics.store.schema import Base

from ..support import make_service, seat_auth, unclaim, ws_auth
from .test_auth import bearer, sign_in


def device(client) -> str:
    r = client.post("/api/auth/device")
    assert r.status_code == 200, r.text
    return r.json()["token"]


def lobby(client, *sessions: str) -> tuple[dict, dict]:
    host = client.post("/api/games", json={"name": "Ann", "config": {"jury": {"enabled": True}}},
                       headers={"X-Session": ", ".join(sessions)} if sessions else {}).json()
    bob = client.post(f"/api/games/{host['game_id']}/join", json={"name": "Bob"}).json()
    return host, bob


# Every seat endpoint, with a body that would otherwise get past validation.
SEAT_REQUESTS = [
    ("GET", "state", None), ("POST", "config", {"config": {"lobby_name": "x"}}), ("POST", "start", None),
    ("POST", "leave", None), ("POST", "color", {"color": "#3cb44b"}), ("POST", "close", None),
    ("POST", "remove", {"player_id": "x"}), ("POST", "action", {"type": "move", "to": [0, 0]}),
    ("POST", "vote", {"candidate_id": "x"}), ("POST", "chat", {"text": "hi"}), ("POST", "reset-link", None),
    ("POST", "discord/connect", {"origin": "http://localhost"}),
]


@pytest.mark.parametrize("method,path,body", SEAT_REQUESTS, ids=[r[1] for r in SEAT_REQUESTS])
def test_every_seat_endpoint_needs_the_owners_session(acct, method, path, body):
    client, _, _ = acct
    host, _ = lobby(client)
    url = f"/api/games/{host['game_id']}/{path}"
    for headers in (seat_auth({"token": host["token"]}), seat_auth({"token": host["token"]}, device(client))):
        r = client.request(method, url, json=body, headers=headers)
        assert r.status_code == 403 and r.json()["error"]["code"] == "account_required", r.text
    assert client.get(f"/api/games/{host['game_id']}/state", headers=seat_auth(host)).status_code == 200


def test_the_websocket_needs_the_owners_session(acct):
    client, _, _ = acct
    host, _ = lobby(client)
    with client.websocket_connect(f"/ws/{host['game_id']}") as ws:
        ws.send_json({"type": "auth", "token": host["token"], "sessions": [device(client)]})
        assert ws.receive_json()["error"]["code"] == "account_required"
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
        assert closed.value.code == 4401
    with client.websocket_connect(f"/ws/{host['game_id']}") as ws:
        ws.send_json(ws_auth(host))
        assert ws.receive_json()["type"] == "state"


def test_a_google_seat_needs_that_google_session(acct):
    client, _, _ = acct
    ann, bob = sign_in(client, "sub-ann", "Ann"), sign_in(client, "sub-bob", "Bob")
    host, _ = lobby(client, ann)
    assert host["session"] is None  # the caller had an account
    for other in (bob, device(client)):
        r = client.get(f"/api/games/{host['game_id']}/state", headers=seat_auth(host, other))
        assert r.status_code == 403 and r.json()["error"]["code"] == "google_account_required"
    assert client.get(f"/api/games/{host['game_id']}/state", headers=seat_auth(host, ann)).status_code == 200


def test_a_rejoin_link_moves_the_tank_and_closes_the_old_devices_sockets(acct):
    client, _, _ = acct
    host, bob = lobby(client)
    gid, phone = host["game_id"], device(client)
    with client.websocket_connect(f"/ws/{gid}") as old_ws, client.websocket_connect(f"/ws/{gid}") as bob_ws:
        old_ws.send_json(ws_auth(host))
        bob_ws.send_json(ws_auth(bob))
        assert old_ws.receive_json()["type"] == "state" and bob_ws.receive_json()["type"] == "state"

        r = client.post(f"/api/games/{gid}/take", headers=seat_auth({"token": host["token"]}, phone))
        assert r.status_code == 200 and r.json()["token"] == host["token"]  # the link keeps working
        msg = old_ws.receive_json()
        assert msg["type"] == "error" and msg["error"]["code"] == "seat_moved"
        with pytest.raises(WebSocketDisconnect):
            old_ws.receive_json()
        client.post(f"/api/games/{gid}/chat", json={"text": "hi"}, headers=seat_auth(bob))
        assert bob_ws.receive_json()["type"] == "state"  # other seats are untouched

    assert client.get(f"/api/games/{gid}/state", headers=seat_auth(host)).status_code == 403
    assert client.get(f"/api/games/{gid}/state", headers=seat_auth({"token": host["token"]}, phone)).status_code == 200
    # Taking a seat you already have changes nothing; the old device can take it back with the link.
    assert client.post(f"/api/games/{gid}/take", headers=seat_auth({"token": host["token"]}, phone)).status_code == 200
    assert client.post(f"/api/games/{gid}/take", headers=seat_auth(host)).status_code == 200
    assert client.get(f"/api/games/{gid}/state", headers=seat_auth(host)).status_code == 200


def test_a_tank_on_a_google_account_cant_be_moved_by_link(acct):
    client, _, _ = acct
    ann = sign_in(client, "sub-ann", "Ann")
    host, _ = lobby(client, ann)
    gid = host["game_id"]
    for session in (device(client), sign_in(client, "sub-eve", "Eve")):
        r = client.post(f"/api/games/{gid}/take", headers=seat_auth(host, session))
        assert r.status_code == 403 and r.json()["error"]["code"] == "google_account_required"
    assert client.post(f"/api/games/{gid}/take", headers=seat_auth(host, ann)).status_code == 200
    assert client.post(f"/api/games/{gid}/take", headers=seat_auth({"token": "nope"}, ann)).status_code == 401


def test_signing_in_moves_the_device_accounts_seats_but_never_a_second_seat(acct):
    client, _, _ = acct
    phone = device(client)
    ann = sign_in(client, "sub-ann", "Ann")
    mine, _ = lobby(client, phone)
    shared, _ = lobby(client, ann)
    other = client.post(f"/api/games/{shared['game_id']}/join", json={"name": "Ann 2"}, headers={"X-Session": phone}).json()
    # Debug local seats: the device holds two seats in one game; the first to join moves.
    first = client.post(f"/api/games/{mine['game_id']}/join", json={"name": "Seat 2"}, headers={"X-Session": phone}).json()

    r = client.post("/api/auth/google", json={"credential": "good:sub-ann:Ann"}, headers={"X-Session": phone})
    signed_in = r.json()["token"]
    held = {(g["game_id"], g["player_id"]) for g in client.get("/api/me/games", headers=bearer(signed_in)).json()}
    assert held == {(mine["game_id"], mine["player_id"]), (shared["game_id"], shared["player_id"])}
    assert client.get(f"/api/games/{mine['game_id']}/state", headers=seat_auth(mine, ann)).status_code == 200
    for stays in (other, first):  # still the device's
        assert client.get(f"/api/games/{stays['game_id']}/state", headers=seat_auth(stays, phone)).status_code == 200
        assert client.get(f"/api/games/{stays['game_id']}/state", headers=seat_auth(stays, ann)).status_code == 403


def test_a_seat_from_before_device_accounts_goes_to_the_first_account_to_use_it(db):
    svc, clock = make_service(db)
    host = svc.create_game("Ann")
    gid, a = host["game_id"], host["player_id"]
    unclaim(svc, gid, a)
    with pytest.raises(ServiceError) as e:
        svc.authenticate(gid, host["token"], [])
    assert e.value.code == "account_required"
    laptop, phone = svc.new_device()["token"], svc.new_device()["token"]
    assert svc.authenticate(gid, host["token"], [laptop]) == a
    with pytest.raises(ServiceError) as e:
        svc.authenticate(gid, host["token"], [phone])
    assert e.value.code == "account_required"
    svc.store.close()

    svc2, _ = make_service(db, clock=clock)
    assert svc2.authenticate(gid, host["token"], [laptop]) == a
    with pytest.raises(ServiceError):
        svc2.authenticate(gid, host["token"], [phone])
    svc2.store.close()


def test_leaving_a_lobby_forgets_the_seat(acct):
    client, svc, _ = acct
    host, bob = lobby(client)
    assert client.post(f"/api/games/{host['game_id']}/leave", headers=seat_auth(bob)).status_code == 200
    assert svc.seat_index.seats_of(svc.session_user(bob["session"]).id) == []


def test_signing_out_ends_the_device_session_too(acct):
    client, svc, _ = acct
    phone = device(client)
    ann = sign_in(client)
    host, _ = lobby(client, phone)
    other = client.post(f"/api/games/{host['game_id']}/join", json={"name": "x"}, headers={"X-Session": ann}).json()
    assert client.post("/api/auth/logout", headers={**bearer(ann), "X-Session": f"{ann}, {phone}"}).status_code == 200
    for seat in (host, other):
        assert client.get(f"/api/games/{seat['game_id']}/state", headers=seat_auth(seat, ann, phone)).status_code == 403


def test_new_devices_are_rate_limited(acct):
    client, _, _ = acct
    codes = [client.post("/api/auth/device").status_code for _ in range(61)]
    assert codes[:60] == [200] * 60 and codes[60] == 429


def test_an_old_database_is_brought_up_to_date(db):
    """Before device accounts, every user had a Google subject and an account held one
    seat per game (a unique index)."""
    engine = database.make_engine(db)
    postgres = engine.dialect.name == "postgresql"
    with engine.begin() as conn:
        if not postgres:
            conn.execute(text("CREATE TABLE users (id VARCHAR NOT NULL PRIMARY KEY, google_sub VARCHAR NOT NULL "
                              "UNIQUE, name VARCHAR NOT NULL, created_at FLOAT NOT NULL)"))
        Base.metadata.create_all(conn)
        if postgres:
            conn.execute(text("ALTER TABLE users ALTER COLUMN google_sub SET NOT NULL"))
        conn.execute(text("CREATE UNIQUE INDEX players_game_user ON players (game_id, user_id)"))
        conn.execute(text("INSERT INTO users VALUES ('u1', 'sub-ann', 'Ann', 0)"))
        conn.execute(text("INSERT INTO auth_sessions VALUES ('h1', 'u1', 0, 1e12)"))
    engine.dispose()

    svc, _ = make_service(db)
    tables = inspect(svc.store.engine)
    assert next(c for c in tables.get_columns("users") if c["name"] == "google_sub")["nullable"]
    assert "players_game_user" not in {i["name"] for i in tables.get_indexes("players")}
    assert svc.store.session_user("h1", 1)[0].name == "Ann"  # kept, and still linked
    session = svc.new_device()["token"]
    host = svc.create_game("Ann", sessions=[session])
    svc.join_game(host["game_id"], "Ann 2", sessions=[session])  # two seats, one account
    if not postgres:
        with svc.store.engine.connect() as conn:
            assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
    svc.store.close()
    make_service(db)[0].store.close()  # and again: nothing left to change
