"""Whose seat a token opens, so a device only keeps the games of the account signed in there."""
from __future__ import annotations

from .test_auth import bearer, sign_in


def owners(client, tokens, session=None):
    r = client.post("/api/seats/owners", json={"tokens": tokens}, headers=bearer(session) if session else {})
    assert r.status_code == 200, r.text
    return r.json()["owners"]


def test_seat_owners_from_each_side(acct):
    client, _, _ = acct
    ann, bob = sign_in(client, "sub-ann", "Ann"), sign_in(client, "sub-bob", "Bob")
    linked = client.post("/api/games", json={"name": "Ann"}, headers=bearer(ann)).json()
    free = client.post(f"/api/games/{linked['game_id']}/join", json={"name": "Anon"}).json()
    left = client.post(f"/api/games/{linked['game_id']}/join", json={"name": "Gone"}).json()
    client.post(f"/api/games/{linked['game_id']}/leave", headers=bearer(left["token"]))
    tokens = [linked["token"], free["token"], left["token"], "not-a-token", "\x00"]
    assert owners(client, tokens, ann) == ["yours", "free", "unknown", "unknown", "unknown"]
    assert owners(client, tokens, bob) == ["other", "free", "unknown", "unknown", "unknown"]
    assert owners(client, tokens) == ["other", "free", "unknown", "unknown", "unknown"]  # signed out
    assert owners(client, []) == []


def test_seat_owners_with_an_expired_session_is_a_401(acct):
    client, _, _ = acct
    r = client.post("/api/seats/owners", json={"tokens": []}, headers=bearer("expired"))
    assert r.status_code == 401
