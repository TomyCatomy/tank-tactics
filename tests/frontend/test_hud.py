"""Browser tests of the game screen's layout and accessibility: the phone tab bar, tab semantics,
disabled actions, the AP countdown bar and keyboard access to the board."""
from __future__ import annotations

import httpx
import pytest

from ..support import seat_auth
from .test_ui import create_game, open_as, phone_page


def started(server, config=None):
    host, bob = create_game(server, config=config)
    with httpx.Client(base_url=server.url) as c:
        assert c.post(f"/api/games/{host['game_id']}/start", headers=seat_auth(host)).status_code == 200
    return host, bob


@pytest.mark.parametrize(("width", "height"), [(320, 568), (390, 664)], ids=["320", "390"])
def test_phone_game_tabs_are_a_bottom_bar_with_icons(server, browser, width, height):
    host, _ = started(server, config={"jury": {"enabled": True}})
    page = phone_page(browser, width, height)
    try:
        open_as(page, server, host)
        page.wait_for_selector("svg.board")
        tabs = page.get_by_role("tab")
        assert tabs.count() == 5
        for i in range(5):
            box = tabs.nth(i).bounding_box()
            assert box["height"] >= 44 and box["x"] >= 0 and box["x"] + box["width"] <= width
            assert abs(box["y"] + box["height"] - (height - 4)) <= 1  # pinned to the bottom of the screen
            assert tabs.nth(i).locator("svg.tab-icon").is_visible()
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        assert abs(tabs.first.bounding_box()["y"] + 44 + 8 - height) <= 9, "the bar stays put when the page scrolls"
        # Nothing hides behind the bar: the end of the panel scrolls clear of it.
        last = page.get_by_role("button", name="Your rejoin link").bounding_box()
        assert last["y"] + last["height"] <= tabs.first.bounding_box()["y"]
        assert page.evaluate("document.documentElement.scrollWidth") == width
    finally:
        page.context.close()


def test_desktop_tabs_sit_on_the_side_panel(server, page):
    host, _ = started(server)
    page.set_viewport_size({"width": 1280, "height": 900})
    open_as(page, server, host)
    tab = page.get_by_role("tab", name="Me")
    side = page.locator(".side").bounding_box()
    assert tab.bounding_box()["y"] - side["y"] < 4  # at the top of the panel, not the bottom of the screen
    assert not tab.locator("svg.tab-icon").is_visible()


def test_tabs_have_tab_semantics_and_arrow_keys(server, page):
    host, _ = started(server)
    open_as(page, server, host)
    me = page.get_by_role("tab", name="Me")
    panel = page.get_by_role("tabpanel")
    assert me.get_attribute("aria-selected") == "true" and me.get_attribute("tabindex") == "0"
    assert me.get_attribute("aria-controls") == panel.get_attribute("id")
    assert panel.get_attribute("aria-labelledby") == me.get_attribute("id")
    assert page.get_by_role("tab", name="Players").get_attribute("tabindex") == "-1"
    me.focus()
    page.keyboard.press("ArrowRight")
    players = page.get_by_role("tab", name="Players")
    assert players.get_attribute("aria-selected") == "true"
    assert page.evaluate("document.activeElement.id") == players.get_attribute("id")
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowLeft")  # wraps round to the last tab
    assert page.get_by_role("tab").last.get_attribute("aria-selected") == "true"


def test_unaffordable_actions_look_disabled_and_say_why(server, page):
    host, _ = started(server, config={"start": {"ap": 0}})
    open_as(page, server, host)
    move = page.locator(".actions-list li", has_text="Move")
    move.wait_for()
    assert "off" in move.get_attribute("class")
    assert move.locator(".why-not").inner_text() == "Needs 1 AP (you have 0)"
    upgrade = page.locator(".actions-list li", has_text="Upgrade range")
    assert "off" in upgrade.get_attribute("class") and upgrade.get_by_role("button", name="Upgrade").is_disabled()


def test_affordable_actions_are_not_marked_off(server, page):
    host, _ = started(server, config={"start": {"ap": 5}})
    open_as(page, server, host)
    move = page.locator(".actions-list li", has_text="Move")
    move.wait_for()
    assert "off" not in (move.get_attribute("class") or "")
    upgrade = page.locator(".actions-list li", has_text="Upgrade range")
    assert upgrade.get_by_role("button", name="Upgrade").is_enabled()


def test_next_ap_has_a_progress_bar(server, page):
    host, _ = started(server)
    open_as(page, server, host)
    bar = page.get_by_role("progressbar", name="Time until the next AP")
    bar.wait_for()
    page.wait_for_function("() => document.querySelector('.ap-bar').hasAttribute('aria-valuenow')")
    assert 0 <= int(bar.get_attribute("aria-valuenow")) <= 100


def test_tanks_are_buttons_you_can_reach_by_keyboard(server, page):
    host, bob = started(server)
    open_as(page, server, host)
    tank = page.get_by_role("button", name="Bob,")
    tank.wait_for(state="attached")
    assert "HP" in tank.get_attribute("aria-label") and "range" in tank.get_attribute("aria-label")
    tank.focus()
    page.keyboard.press("Enter")
    page.locator(".sheet").get_by_role("button", name="Shoot").wait_for()
    page.keyboard.press("Escape")
    page.locator("#skip-link").focus()
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.closest('svg.board') !== null")


@pytest.mark.parametrize(("width", "height"), [(320, 568), (390, 664)], ids=["320", "390"])
def test_phone_lobby_tabs_are_at_the_bottom(server, browser, width, height):
    host, _ = create_game(server)
    page = phone_page(browser, width, height)
    try:
        open_as(page, server, host)
        page.wait_for_selector(".lobby-overview.active")
        tab = page.get_by_role("tab", name="Lobby")
        box = tab.bounding_box()
        assert box["height"] >= 44 and box["y"] + box["height"] >= height - 6
        assert page.get_by_role("tabpanel").get_attribute("aria-labelledby") == tab.get_attribute("id")
    finally:
        page.context.close()
