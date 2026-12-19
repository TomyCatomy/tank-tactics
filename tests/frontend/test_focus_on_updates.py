"""Keyboard focus survives state pushes: the tab bars and the open tab's panel are updated in
place, so a focused tab, player row or button keeps its focus when an AP tick, a chat message
or someone joining arrives."""
from __future__ import annotations

import httpx

from ..support import seat_auth
from . import test_live_updates as live
from .test_ui import create_game, open_as, phone_page

server = live.server  # on the real clock, so the scheduler really sends AP ticks

ACTIVE_ID = "() => document.activeElement.id"


def say(server, player, text: str) -> None:
    with httpx.Client(base_url=server.url) as c:
        r = c.post(f"/api/games/{player['game_id']}/chat", json={"to_id": None, "text": text}, headers=seat_auth(player))
        assert r.status_code == 201, r.text


def test_focused_tab_survives_ap_ticks(server, page):
    host, _ = create_game(server, config=live.FAST)
    live.start(server, host)
    open_as(page, server, host)
    page.get_by_role("tab", name="Me").focus()
    live.wait_for_ticks(server, host, 2)
    page.wait_for_timeout(300)  # let the last push render
    assert page.evaluate(ACTIVE_ID) == "game-tab-me"


def test_focused_tab_survives_the_chat_badge_changing(server, page):
    host, bob = create_game(server)
    live.start(server, host)
    open_as(page, server, host)
    page.get_by_role("tab", name="Me").focus()
    say(server, bob, "hello")
    page.locator("#game-tab-chat .count", has_text="1").wait_for()
    assert page.evaluate(ACTIVE_ID) == "game-tab-me"
    # The chat tab itself is rebuilt when its count changes, but keeps the focus too.
    page.locator("#game-tab-chat").focus()
    say(server, bob, "again")
    page.locator("#game-tab-chat .count", has_text="2").wait_for()
    assert page.evaluate(ACTIVE_ID) == "game-tab-chat"


def test_focused_player_row_survives_ap_ticks(server, page):
    host, _ = create_game(server, config=live.FAST)
    live.start(server, host)
    open_as(page, server, host)
    page.get_by_role("tab", name="Players").click()
    row = page.locator(".plist li", has_text="(you)")
    row.focus()
    before = row.inner_text()
    live.wait_for_ticks(server, host, 2)
    page.wait_for_function("t => document.activeElement.innerText !== t", arg=before, timeout=5_000)
    assert row.evaluate("el => el === document.activeElement"), "the row lost focus"
    # The kept row still opens the sheet of the player it shows.
    page.keyboard.press("Enter")
    assert page.locator(".sheet").get_by_role("button", name="Upgrade range").count() == 1


def test_focused_upgrade_button_survives_ap_ticks(server, page):
    host, _ = create_game(server, config=live.FAST)
    live.start(server, host)
    open_as(page, server, host)
    upgrade = page.locator(".actions-list").get_by_role("button", name="Upgrade")
    live.wait_for_ticks(server, host, 3)  # it costs 3 AP
    page.wait_for_function("() => !document.querySelector('.actions-list button').disabled", timeout=5_000)
    upgrade.focus()
    before = page.locator(".me .stats").inner_text()
    page.wait_for_function("t => document.querySelector('.me .stats').innerText !== t", arg=before, timeout=5_000)
    assert upgrade.evaluate("el => el === document.activeElement"), "the button lost focus"


def test_phone_lobby_tab_keeps_focus_when_someone_joins(server, browser):
    host, _ = create_game(server)
    page = phone_page(browser, 390, 664)
    try:
        open_as(page, server, host)
        tab = page.get_by_role("tab", name="Players (2)")
        tab.focus()
        with httpx.Client(base_url=server.url) as c:
            r = c.post(f"/api/games/{host['game_id']}/join", json={"name": "Cleo"})
            assert r.status_code in (200, 201), r.text
        page.get_by_role("tab", name="Players (3)").wait_for()
        assert page.evaluate(ACTIVE_ID) == "lobby-tab-players"
    finally:
        page.context.close()
