"""Replies that arrive late, after the page has moved on or newer state has arrived, change nothing."""
from __future__ import annotations

import httpx

from .test_ui import be_device_of


def hold(page, pattern: str, fetch: bool = False) -> list:
    """Hold requests matching ``pattern`` (with ``fetch``, answer them at once but hold the reply)."""
    held: list = []
    page.route(pattern, lambda route: held.append((route, route.fetch()) if fetch else route))
    return held


def wait_for(page, held: list) -> None:
    for _ in range(50):
        if held:
            return
        page.wait_for_timeout(100)
    raise AssertionError("the request never went out")


def test_refresh_from_the_previous_game_is_not_drawn_into_the_next(server, page):
    with httpx.Client(base_url=server.url) as c:  # game A has the longer log
        a = c.post("/api/games", json={"name": "Ann"}).json()
        for n in ("P2", "P3", "P4", "P5"):
            c.post(f"/api/games/{a['game_id']}/join", json={"name": n}).raise_for_status()
        b = c.post("/api/games", json={"name": "Bea"}, headers={"X-Session": a["session"]}).json()
        c.post(f"/api/games/{b['game_id']}/join", json={"name": "Zed"}).raise_for_status()
    be_device_of(page, server, a)
    page.goto(f"{server.url}/#/g/{b['game_id']}?t={b['token']}")
    page.wait_for_selector("text=Zed")
    page.goto(f"{server.url}/#/g/{a['game_id']}?t={a['token']}")
    page.wait_for_selector("text=P5")

    held = hold(page, f"**/api/games/{a['game_id']}/state")  # the refresh after chatting in A
    box = page.locator(".lobby-chat textarea")
    box.fill("hello")
    box.press("Enter")
    wait_for(page, held)
    page.evaluate(f"location.hash = '#/g/{b['game_id']}'")
    page.wait_for_selector("text=Zed")
    held[0].continue_()
    page.wait_for_timeout(1000)
    assert page.locator(".game-code-id").inner_text() == b["game_id"]
    with httpx.Client(base_url=server.url) as c:  # and B's live pushes still land
        c.post(f"/api/games/{b['game_id']}/join", json={"name": "Newcomer"}).raise_for_status()
    page.wait_for_selector("text=Newcomer", timeout=3000)
    assert page.locator(".game-code-id").inner_text() == b["game_id"]
