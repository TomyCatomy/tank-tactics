"""Opening a rejoin link on a device that already holds a seat in that game."""
from __future__ import annotations

import httpx

from ..support import seat_auth
from .test_ui import be_device_of, create_game


def saved_game(page, gid: str) -> dict:
    return page.evaluate("JSON.parse(localStorage.getItem('tt.games') || '{}')").get(gid, {})


def test_an_old_rejoin_link_does_not_replace_the_working_seat(server, page):
    host, _ = create_game(server)
    gid = host["game_id"]
    with httpx.Client(base_url=server.url) as c:
        new = c.post(f"/api/games/{gid}/reset-link", headers=seat_auth(host)).json()["token"]
    be_device_of(page, server, host)
    page.goto(f"{server.url}/#/g/{gid}?t={new}")  # the current link: this device plays the tank
    page.wait_for_selector("text=Bob")
    page.goto(f"{server.url}/#/g/{gid}?t={host['token']}")  # later, an old copy from before the reset
    page.wait_for_selector("text=no longer works")
    page.wait_for_selector("text=Bob")  # the game opens with the seat that works
    assert saved_game(page, gid).get("token") == new


def test_another_seats_link_keeps_your_own_seat(server, page):
    host, bob = create_game(server)
    gid = host["game_id"]
    be_device_of(page, server, host)
    page.goto(f"{server.url}/#/g/{gid}?t={host['token']}")
    page.wait_for_selector("text=Bob")
    page.goto(f"{server.url}/#/g/{gid}?t={bob['token']}")  # Bob's link, opened on this device
    page.wait_for_selector(".seat-switch")  # now playing as Bob, and Host is still here
    tokens = page.evaluate(f"""() => {{
        const v = JSON.parse(localStorage.getItem('tt.games'))['{gid}'];
        return [v.token, ...Object.values(v.seats || {{}}).map((s) => s.token)];
    }}""")
    assert tokens[0] == bob["token"] and host["token"] in tokens
    page.locator(".seat-switch select").select_option(label="Host")
    page.wait_for_function("() => document.querySelector('.seat-switch select')?.selectedOptions[0]?.text === 'Host'")
    assert {s["playerId"] for s in page.evaluate(f"""() => {{
        const v = JSON.parse(localStorage.getItem('tt.games'))['{gid}'];
        return [{{playerId: v.playerId}}, ...Object.keys(v.seats || {{}}).map((playerId) => ({{playerId}}))];
    }}""")} == {host["player_id"], bob["player_id"]}  # switching back keeps Bob's seat too


def test_seat_picker_does_not_make_phones_zoom(server, browser):
    host, bob = create_game(server)
    gid = host["game_id"]
    context = browser.new_context(viewport={"width": 390, "height": 664}, is_mobile=True, has_touch=True)
    try:
        page = context.new_page()
        be_device_of(page, server, host)
        page.goto(f"{server.url}/#/g/{gid}?t={host['token']}")
        page.wait_for_selector(".game-code")
        page.goto(f"{server.url}/#/g/{gid}?t={bob['token']}")
        size = page.locator(".seat-switch select").evaluate("el => parseFloat(getComputedStyle(el).fontSize)")
        assert size >= 16  # iOS zooms in on focusing a field under 16px
    finally:
        context.close()
