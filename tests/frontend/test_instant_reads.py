"""Opening a game shows its last known state at once: the view seen before, or one the start page
fetched ahead, is drawn without waiting for the server, and the live state replaces it."""
from __future__ import annotations

import httpx

from .test_ui import create_game, open_as


def go_home(page) -> None:
    page.evaluate("location.hash = '#/'")
    page.wait_for_selector(".home-games li")


def open_from_home(page, game_id: str) -> None:
    page.locator(".home-games li", has_text=game_id).click()


def test_reopening_a_game_shows_it_while_the_server_is_unreachable(server, page):
    host, _ = create_game(server)
    open_as(page, server, host)
    page.wait_for_selector("text=Bob")
    go_home(page)
    server.stop()
    try:
        open_from_home(page, host["game_id"])
        page.wait_for_selector(".game-code", timeout=2000)
        assert page.locator("#app").get_by_text("Bob").first.is_visible()
        assert page.locator(".spinner").count() == 0
        page.wait_for_selector("#conn-badge")  # says it isn't live
    finally:
        server.start()
    page.wait_for_selector("#conn-badge", state="detached")


def test_cached_view_is_replaced_by_the_live_one(server, page):
    host, _ = create_game(server)
    open_as(page, server, host)
    go_home(page)
    with httpx.Client(base_url=server.url) as c:
        c.post(f"/api/games/{host['game_id']}/join", json={"name": "Carol"}).raise_for_status()
    open_from_home(page, host["game_id"])
    page.locator("#app").get_by_text("Carol").first.wait_for()
    page.wait_for_timeout(1300)  # past the point where a slow update would show a badge
    assert page.locator("#conn-badge").count() == 0


def test_start_page_fetches_live_games_ahead(server, page):
    host, _ = create_game(server)
    open_as(page, server, host)  # saves the seat on this device
    with page.expect_response(lambda r: r.url.endswith(f"/api/games/{host['game_id']}/state")):
        page.goto(server.url)  # a fresh page load: nothing cached in memory yet
    server.stop()
    try:
        open_from_home(page, host["game_id"])
        page.wait_for_selector(".game-code", timeout=2000)
        assert page.locator("#app").get_by_text("Bob").first.is_visible()
    finally:
        server.start()


def test_start_page_skips_finished_games(server, page):
    host, _ = create_game(server)
    open_as(page, server, host)
    page.evaluate(f"""() => {{
        const all = JSON.parse(localStorage.getItem('tt.games'));
        all['{host["game_id"]}'].status = 'finished';
        localStorage.setItem('tt.games', JSON.stringify(all));
    }}""")
    fetched = []
    page.on("request", lambda r: fetched.append(r.url) if "/state" in r.url else None)
    page.goto(server.url)
    page.wait_for_selector(".home-games li")
    page.wait_for_timeout(2500)  # the prefetch runs when the page is idle, at most 2 s in
    assert not fetched
    page.locator(".home-games li").hover()  # pointing at it still fetches it
    page.wait_for_timeout(500)
    assert fetched
