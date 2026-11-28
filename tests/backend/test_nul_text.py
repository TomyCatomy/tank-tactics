"""NUL (U+0000) in client text is a clean 400, never stored (NOTES.md 41).

SQLite stores NUL happily, but Postgres text and JSON columns refuse it, which used to
make these requests 500 in production. Every test runs on the ``db`` fixture, so with
``TEST_DATABASE_URL`` set they also run against Postgres; on SQLite alone they still
check that nothing with a NUL gets as far as the database.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tank_tactics.api import create_app
from tank_tactics.config import ConfigError, GameConfig, is_storable_text

from tank_tactics.service import ServiceError

from ..support import fake_google_verifier, make_service, seat_auth

NUL = "nul\u0000byte"


@pytest.fixture
def stored(db):
    """(client, service) over a real database, with Google sign-in on."""
    svc, _ = make_service(db, action_rate_per_second=100, google_client_id="test-client")
    with TestClient(create_app(svc, google_verifier=fake_google_verifier)) as client:
        yield client, svc


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def assert_bad_request(r, code: str = "bad_request") -> None:
    assert r.status_code == 400, r.text
    assert r.json()["error"]["code"] == code


def lobby(client) -> dict:
    host = client.post("/api/games", json={"name": "Ann"}).json()
    client.post(f"/api/games/{host['game_id']}/join", json={"name": "Bob"})
    return host


def test_storable_text():
    assert is_storable_text("🙂 Tänk 坦克\n\t")
    for bad in ("\u0000", NUL, "\ud800"):
        assert not is_storable_text(bad)


def test_names_with_nul_are_rejected(stored):
    client, svc = stored
    assert_bad_request(client.post("/api/games", json={"name": NUL}))
    host = lobby(client)
    assert_bad_request(client.post(f"/api/games/{host['game_id']}/join", json={"name": NUL}))
    assert [p.name for p in svc.store.load_game(host["game_id"]).players] == ["Ann", "Bob"]


def test_chat_with_nul_is_rejected(stored):
    client, svc = stored
    host = lobby(client)
    gid = host["game_id"]
    for text in (NUL, "\u0000"):
        assert_bad_request(client.post(f"/api/games/{gid}/chat", json={"text": text}, headers=seat_auth(host)))
    assert svc.store.load_messages(gid) == []


@pytest.mark.parametrize("patch", [
    {"lobby_name": NUL},
    {"notifications": {"discord_webhook_url": f"https://discord.com/api/webhooks/1/{NUL}"}},
    {"ap": {"rrule": f"FREQ=DAILY;{NUL}"}},
    {"ap": {"timezone": f"Europe/{NUL}"}},
], ids=["lobby-name", "webhook", "rrule", "timezone"])
def test_config_text_with_nul_is_rejected(stored, patch):
    client, svc = stored
    assert_bad_request(client.post("/api/games", json={"name": "Ann", "config": patch}), "invalid_config")
    host = lobby(client)
    gid = host["game_id"]
    r = client.post(f"/api/games/{gid}/config", json={"config": patch}, headers=seat_auth(host))
    assert_bad_request(r, "invalid_config")
    assert svc.store.load_game(gid).config == GameConfig()


def test_schedule_preview_with_nul_is_rejected(stored):
    client, _ = stored
    for body in ({"rrule": NUL, "timezone": "UTC"}, {"rrule": "FREQ=DAILY", "timezone": NUL}):
        assert_bad_request(client.post("/api/schedule/preview", json=body))


def test_ids_and_tokens_with_nul_are_not_found(stored):
    client, _ = stored
    host = lobby(client)
    assert client.get("/api/games/nul%00byte").status_code == 404
    session = client.post("/api/auth/google", json={"credential": "good:sub-ann:Ann"}).json()["token"]
    assert client.post("/api/me/games/nul%00byte/claim", headers=bearer(session)).status_code == 404
    r = client.post("/api/me/seats/link", json={"tokens": [NUL, host["token"]]}, headers=bearer(session))
    assert r.status_code == 200 and r.json()["linked"] == 0  # already on the device account it was made with


def test_google_name_with_nul_is_cleaned(stored):
    client, svc = stored
    r = client.post("/api/auth/google", json={"credential": f"good:sub-ann:{NUL}"})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["name"] == "nulbyte"
    assert client.post("/api/auth/google", json={"credential": f"good:{NUL}:Ann"}).status_code == 401


def test_service_rejects_nul_without_the_api(db):
    svc, _ = make_service(db)
    with pytest.raises(ServiceError) as e:
        svc.create_game(NUL)
    assert e.value.code == "invalid_name"
    host = svc.create_game("Ann")
    gid = host["game_id"]
    with pytest.raises(ServiceError) as e:
        svc.send_message(gid, host["player_id"], None, NUL)
    assert e.value.code == "bad_request"
    with pytest.raises(ConfigError):
        GameConfig().with_overrides({"lobby_name": NUL})
