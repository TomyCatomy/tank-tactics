"""Browser tests of the game screen's layout and accessibility: the phone tab bar, the tab keys,
greyed-out actions, the AP progress bar, the keyboard on the board and reduced motion."""
from __future__ import annotations

import httpx

from ..support import seat_auth
from .test_ui import create_game, open_as, phone_page


def started(server, config=None) -> list[dict]:
    seats = create_game(server, config=config)
    with httpx.Client(base_url=server.url) as c:
        assert c.post(f"/api/games/{seats[0]['game_id']}/start", headers=seat_auth(seats[0])).status_code == 200
    return seats


def test_phone_game_tabs_are_a_bottom_bar_with_icons(server, browser):
    host, _ = started(server)
    page = phone_page(browser, 390, 664)
    try:
        open_as(page, server, host)
        page.wait_for_selector("svg.board")
        bar = page.get_by_role("tablist").bounding_box()
        assert abs(bar["y"] + bar["height"] - 664) <= 1 and bar["width"] == 390  # pinned along the bottom
        tab = page.get_by_role("tab", name="Players")
        assert tab.locator("svg.ico").is_visible()
        box = tab.bounding_box()
        assert box["height"] >= 44 and box["width"] >= 44
        tab.click()
        assert tab.get_attribute("aria-selected") == "true"
        panel = page.get_by_role("tabpanel")
        assert panel.get_attribute("aria-labelledby") == "tab-players"
        rows = page.locator(".side .plist").bounding_box()
        assert rows["y"] < 664 - bar["height"], "picking a tab brings its panel into view above the bar"
    finally:
        page.context.close()


def test_desktop_tabs_follow_the_arrow_keys(server, page):
    host, _ = started(server)
    page.set_viewport_size({"width": 1280, "height": 900})
    open_as(page, server, host)
    page.wait_for_selector("svg.board")
    me = page.get_by_role("tab", name="Me")
    assert me.get_attribute("tabindex") == "0" and page.get_by_role("tab", name="Log").get_attribute("tabindex") == "-1"
    me.focus()
    page.keyboard.press("ArrowRight")
    players = page.get_by_role("tab", name="Players")
    assert players.get_attribute("aria-selected") == "true"
    assert players.evaluate("el => el === document.activeElement")
    page.keyboard.press("End")
    last = page.get_by_role("tab").last
    assert last.get_attribute("aria-selected") == "true" and last.evaluate("el => el === document.activeElement")
    page.keyboard.press("ArrowRight")  # wraps round to the first
    assert me.get_attribute("aria-selected") == "true"


def test_unaffordable_actions_are_greyed_out_with_the_reason(server, page):
    host, _ = started(server, config={"start": {"ap": 0}})
    open_as(page, server, host)
    move = page.locator(".actions-list li", has_text="Move")
    move.wait_for()
    assert move.get_attribute("aria-disabled") == "true" and "off" in move.get_attribute("class")
    assert "Tap a highlighted tile" in move.inner_text() and "Needs 1 AP (you have 0)" in move.inner_text()
    upgrade = page.locator(".actions-list li", has_text="Upgrade range")
    assert upgrade.get_by_role("button", name="Upgrade").is_disabled()


def test_affordable_actions_are_not_greyed_out(server, page):
    host, _ = started(server, config={"start": {"ap": 5}})
    open_as(page, server, host)
    move = page.locator(".actions-list li", has_text="Move")
    move.wait_for()
    assert move.get_attribute("aria-disabled") is None and "off" not in move.get_attribute("class")
    assert page.locator(".actions-list li", has_text="Upgrade range").get_by_role("button", name="Upgrade").is_enabled()


def test_ap_countdown_has_a_progress_bar(server, page):
    host, _ = started(server, config={"debug": {"fast_ticks": True, "tick_seconds": 4}})
    open_as(page, server, host)
    bar = page.get_by_role("progressbar", name="Time until the next AP")
    bar.wait_for()
    page.wait_for_function("() => document.querySelector('.bar').getAttribute('aria-valuenow') !== null")
    first = int(bar.get_attribute("aria-valuenow"))
    assert 0 <= first <= 100
    page.wait_for_function(f"() => +document.querySelector('.bar').getAttribute('aria-valuenow') !== {first}", timeout=6000)


def test_tanks_work_from_the_keyboard(server, page):
    host, _ = started(server)
    open_as(page, server, host)
    mine = page.locator("svg.board .tank.me")
    assert mine.get_attribute("role") == "button" and "(you)" in mine.get_attribute("aria-label")
    mine.focus()
    page.keyboard.press("Enter")
    page.locator(".sheet", has_text="Upgrade range").wait_for()


def test_own_tank_bobs_unless_motion_is_reduced(server, browser):
    host, _ = started(server)
    for motion, want in (("no-preference", "bob"), ("reduce", "none")):
        page = browser.new_context(reduced_motion=motion).new_page()
        try:
            open_as(page, server, host)
            body = page.locator("svg.board .tank.me .tank-body")
            assert body.evaluate("el => getComputedStyle(el).animationName") == want, motion
        finally:
            page.context.close()
