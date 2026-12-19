"""The action sheet is a proper modal dialog: it has a name, keeps Tab inside it, and gives the
keyboard focus back to the tank or tile that opened it when it closes."""
from __future__ import annotations

import re

import httpx

from ..support import seat_auth
from .test_ui import create_game, open_as

FOCUSED_KEY = "document.activeElement?.dataset?.key || document.activeElement?.tagName"


def started(server, page):
    host, bob = create_game(server, config={"start": {"ap": 9}})
    with httpx.Client(base_url=server.url) as c:
        c.post(f"/api/games/{host['game_id']}/start", headers=seat_auth(host)).raise_for_status()
    open_as(page, server, host)
    page.wait_for_selector("svg.board")
    return host, bob


def open_with_keyboard(page, locator):
    locator.focus()
    page.keyboard.press("Enter")
    page.locator(".sheet").wait_for()


def bob_tank(page):
    return page.get_by_role("button", name=re.compile(r"^\W*Bob\W*, 3 of 3 HP"))


def test_sheet_is_named_by_its_heading(server, page):
    started(server, page)
    open_with_keyboard(page, bob_tank(page))
    dialog = page.get_by_role("dialog", name=re.compile("Bob"))
    dialog.wait_for()
    assert dialog.get_attribute("aria-modal") == "true"


def test_escape_and_close_give_focus_back_to_the_tank(server, page):
    host, bob = started(server, page)
    for close in (lambda: page.keyboard.press("Escape"),
                  lambda: page.get_by_role("button", name="Close").click()):
        open_with_keyboard(page, bob_tank(page))
        close()
        page.locator(".sheet").wait_for(state="detached")
        assert page.evaluate(FOCUSED_KEY) == f"tank-{bob['player_id']}"


def test_focus_survives_a_board_redraw_while_the_sheet_is_open(server, page):
    host, bob = started(server, page)
    open_with_keyboard(page, bob_tank(page))
    with httpx.Client(base_url=server.url) as c:  # Bob acts: a state push redraws the board
        c.post(f"/api/games/{host['game_id']}/action", headers=seat_auth(bob), json={"type": "upgrade"}).raise_for_status()
    page.locator(".sheet", has_text="Range 4").wait_for()
    page.keyboard.press("Escape")
    page.locator(".sheet").wait_for(state="detached")
    assert page.evaluate(FOCUSED_KEY) == f"tank-{bob['player_id']}"


def test_after_moving_focus_lands_on_your_tank(server, page):
    host, _ = started(server, page)
    page.locator(".move-target").first.wait_for()
    open_with_keyboard(page, page.locator(".move-target").first)
    page.locator(".sheet button", has_text="Move").first.click()
    page.locator(".sheet").wait_for(state="detached")
    page.locator(f".tank.mine[data-key='tank-{host['player_id']}']").wait_for()
    page.wait_for_timeout(500)  # once the move's state push has redrawn the board
    assert page.evaluate(FOCUSED_KEY) == f"tank-{host['player_id']}"


def test_tab_stays_inside_the_open_sheet(server, page):
    started(server, page)
    open_with_keyboard(page, bob_tank(page))
    inside = "!!document.activeElement?.closest('.sheet')"
    for key in ["Tab"] * 12 + ["Shift+Tab"] * 12:
        page.keyboard.press(key)
        assert page.evaluate(inside), key
