"""Whose seat a token opens, so a device only keeps the games of its own accounts."""
from __future__ import annotations

from ..support import seat_auth, unclaim
from .test_auth import sign_in


def owners(client, tokens, *sessions):
    r = client.post("/api/seats/owners", json={"tokens": tokens}, headers={"X-Session": ", ".join(sessions)})
    assert r.status_code == 200, r.text
    return r.json()["owners"]


def test_seat_owners_from_each_side(acct):
    client, svc, _ = acct
    ann, bob = sign_in(client, "sub-ann", "Ann"), sign_in(client, "sub-bob", "Bob")
    linked = client.post("/api/games", json={"name": "Ann"}, headers={"X-Session": ann}).json()
    gid = linked["game_id"]
    device = client.post(f"/api/games/{gid}/join", json={"name": "Anon"}).json()
    free = client.post(f"/api/games/{gid}/join", json={"name": "Old"}).json()
    unclaim(svc, gid, free["player_id"])
    left = client.post(f"/api/games/{gid}/join", json={"name": "Gone"}).json()
    client.post(f"/api/games/{gid}/leave", headers=seat_auth(left))
    tokens = [linked["token"], device["token"], free["token"], left["token"], "not-a-token", "\x00"]
    unknown = ["unknown"] * 3
    assert owners(client, tokens, ann) == ["yours", "other", "free", *unknown]
    assert owners(client, tokens, bob) == ["other", "other", "free", *unknown]
    assert owners(client, tokens, device["session"]) == ["other", "yours", "free", *unknown]
    assert owners(client, tokens, ann, device["session"]) == ["yours", "yours", "free", *unknown]
    assert owners(client, tokens) == ["other", "other", "free", *unknown]
    assert owners(client, tokens, "expired") == ["other", "other", "free", *unknown]  # unknown sessions don't count
    assert owners(client, []) == []
