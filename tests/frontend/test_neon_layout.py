"""The game screen's tabs, actions and board: phone tab bar, disabled actions, keyboard use."""
from __future__ import annotations

import re

import httpx

from ..support import seat_auth
from .test_ui import create_game, open_as, phone_page


def started(server, config=None):
    host, bob = create_game(server, config=config)
    with httpx.Client(base_url=server.url) as c:
        assert c.post(f"/api/games/{host['game_id']}/start", headers=seat_auth(host)).status_code == 200
    return host, bob


def test_phone_tabs_are_a_bar_at_the_bottom_of_the_screen(server, browser):
    host, _ = started(server, config={"jury": {"enabled": True}})
    page = phone_page(browser, 390, 844)
    try:
        open_as(page, server, host)
        page.wait_for_selector("svg.board")
        tabs = page.get_by_role("tab")
        assert [t.inner_text().strip() for t in tabs.all()] == ["Me", "Players", "Log", "Chat", "Jury"]
        for y in (0, 600):  # stays put while the page scrolls
            page.evaluate(f"scrollTo(0, {y})")
            bar = page.locator(".game .tabs").bounding_box()
            assert abs(bar["y"] + bar["height"] - 844) <= 1 and bar["width"] == 390
        for t in tabs.all():
            box = t.bounding_box()
            assert box["height"] >= 44 and box["width"] >= 44
            assert t.locator("svg.ico").is_visible()
        page.get_by_role("tab", name="Log").click()
        assert page.get_by_role("tab", name="Log").get_attribute("aria-selected") == "true"
        panel = page.get_by_role("tabpanel")
        assert panel.get_attribute("aria-labelledby") == "game-tab-log"
        panel.locator(".log").wait_for()
        # The panel is brought into view, above the bar.
        box = panel.bounding_box()
        assert box["y"] < page.locator(".game .tabs").bounding_box()["y"]
    finally:
        page.context.close()


def test_desktop_tabs_sit_in_the_side_panel(server, page):
    host, _ = started(server)
    page.set_viewport_size({"width": 1280, "height": 900})
    open_as(page, server, host)
    side, tab = page.locator(".side").bounding_box(), page.get_by_role("tab", name="Me").bounding_box()
    assert side["y"] <= tab["y"] <= side["y"] + 80


def test_tabs_follow_the_arrow_keys(server, page):
    host, _ = started(server)
    open_as(page, server, host)
    page.get_by_role("tab", name="Me").focus()
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.id") == "game-tab-players"
    assert page.get_by_role("tab", name="Players").get_attribute("aria-selected") == "true"
    page.keyboard.press("End")
    assert page.evaluate("document.activeElement.id") == "game-tab-jury"
    page.keyboard.press("ArrowRight")  # wraps around
    assert page.evaluate("document.activeElement.id") == "game-tab-me"
    assert page.get_by_role("tab", name="Me").get_attribute("tabindex") == "0"
    assert page.get_by_role("tab", name="Log").get_attribute("tabindex") == "-1"


def test_unaffordable_actions_are_disabled_with_the_reason(server, page):
    host, _ = started(server)  # everyone starts with 0 AP
    open_as(page, server, host)
    move = page.locator(".actions-list li", has_text="Move")
    move.wait_for()
    assert move.get_attribute("aria-disabled") == "true" and "off" in move.get_attribute("class")
    assert "Tap a highlighted tile" in move.inner_text()  # how, as well as why not
    assert move.locator(".why-not").inner_text() == "Needs 1 AP (you have 0)"
    assert page.get_by_role("button", name="Upgrade").is_disabled()


def test_affordable_actions_look_available(server, page):
    host, _ = started(server, config={"start": {"ap": 1}})
    open_as(page, server, host)
    move = page.locator(".actions-list li", has_text="Move")
    move.wait_for()
    assert move.get_attribute("aria-disabled") is None and move.locator(".why-not").count() == 0


def test_next_ap_progress_bar(server, page):
    host, _ = started(server, config={"debug": {"fast_ticks": True}})
    open_as(page, server, host)
    bar = page.get_by_role("progressbar", name="Time until the next AP")
    bar.wait_for()
    page.wait_for_function("() => document.querySelector('.ap-bar').hasAttribute('aria-valuenow')")
    assert 0 <= int(bar.get_attribute("aria-valuenow")) <= 100


def test_tanks_are_buttons_with_spoken_names(server, page):
    host, bob = started(server)
    open_as(page, server, host)
    tank = page.get_by_role("button", name=re.compile(r"^\W*Bob\W*, 3 of 3 HP"))
    tank.focus()
    page.keyboard.press("Enter")
    page.locator(".sheet").wait_for()
    page.get_by_role("button", name="Open DM").wait_for()
    assert page.get_by_role("button", name=re.compile(r"^\W*Host\W*\(you\), 3 of 3 HP")).count() == 1
