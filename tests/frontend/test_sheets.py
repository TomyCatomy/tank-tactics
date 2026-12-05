"""Action sheets: an action closes the sheet it was sent from, never one opened since."""
from __future__ import annotations

import httpx

from ..support import seat_auth
from .test_ui import be_device_of, create_game


def open_started_game(server, page) -> tuple[str, dict]:
    host, bob = create_game(server, config={"start": {"ap": 9}})
    gid = host["game_id"]
    with httpx.Client(base_url=server.url) as c:
        c.post(f"/api/games/{gid}/start", headers=seat_auth(host)).raise_for_status()
    be_device_of(page, server, host)
    page.goto(f"{server.url}/#/g/{gid}?t={host['token']}")
    page.wait_for_selector("svg.board")
    return gid, host


def open_sheet_of(page, name: str):
    page.get_by_role("tab", name="Players").click()
    page.locator(".plist li", has_text=name).click()
    return page.locator(f".sheet h2:has-text('{name}')")


def test_an_action_closes_its_own_sheet(server, page):
    open_started_game(server, page)
    sheet = open_sheet_of(page, "Host")
    sheet.wait_for()
    page.locator(".sheet button", has_text="Upgrade range").click()
    sheet.wait_for(state="detached")


def test_a_finished_action_leaves_a_sheet_opened_meanwhile_open(server, page):
    gid, host = open_started_game(server, page)
    held: list = []
    page.route(f"**/api/games/{gid}/action", lambda route: held.append(route))
    page.locator(".actions-list button", has_text="Upgrade").click()  # from the Me tab, no sheet
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(100)
    assert held
    bob = open_sheet_of(page, "Bob")  # while the upgrade is on its way
    bob.wait_for()
    held[0].continue_()
    with httpx.Client(base_url=server.url) as c:  # the upgrade landed...
        for _ in range(50):
            me = next(p for p in c.get(f"/api/games/{gid}/state", headers=seat_auth(host)).json()["players"]
                      if p["id"] == host["player_id"])
            if me["action_range"] == 4:
                break
            page.wait_for_timeout(100)
    assert me["action_range"] == 4
    page.wait_for_timeout(500)  # ...and its reply has been handled
    assert bob.count() == 1
