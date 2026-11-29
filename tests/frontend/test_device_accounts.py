"""A tank is played from one device (account) at a time: rejoin links move it, and the
device that loses it is told (NOTES.md 42-46)."""
from __future__ import annotations

from .test_sign_out import sign_in
from .test_ui import create_game, fake_google, open_as, saved_games, visible_text


def test_opening_a_rejoin_link_moves_the_tank_and_tells_the_old_device(server, browser):
    host, _ = create_game(server)
    old, new = browser.new_context(), browser.new_context()
    laptop, phone = old.new_page(), new.new_page()
    open_as(laptop, server, host)
    assert host["game_id"] in saved_games(laptop)

    open_as(phone, server, host, own=False)  # the link, on another device
    laptop.wait_for_selector("text=This tank moved to another device")
    assert "rejoin link" in visible_text(laptop, "#app")
    assert saved_games(laptop) == {}
    assert phone.locator(".game-code").count() == 1 and phone.locator("text=This tank moved").count() == 0
    old.close()
    new.close()


def test_a_device_whose_tank_is_elsewhere_can_move_it_back(server, browser):
    host, _ = create_game(server)
    a, b = browser.new_context(), browser.new_context()
    first, second = a.new_page(), b.new_page()
    open_as(first, server, host)
    # The second device has the seat saved, as a device that had it before would.
    second.goto(server.url)
    second.wait_for_selector("text=Create a game")
    second.evaluate("([gid, token]) => localStorage.setItem('tt.games', JSON.stringify({[gid]: {token}}))",
                    [host["game_id"], host["token"]])
    second.goto(f"{server.url}/#/g/{host['game_id']}")
    second.wait_for_selector("text=This tank is played on another device")

    second.click("text=Move it to this device")
    second.wait_for_selector(".game-code")
    first.wait_for_selector("text=This tank moved to another device")
    a.close()
    b.close()


def test_removing_a_tank_played_elsewhere_forgets_it(server, browser):
    host, _ = create_game(server)
    a, b = browser.new_context(), browser.new_context()
    open_as(a.new_page(), server, host)
    page = b.new_page()
    page.goto(server.url)
    page.wait_for_selector("text=Create a game")
    page.evaluate("([gid, token]) => localStorage.setItem('tt.games', JSON.stringify({[gid]: {token}}))",
                  [host["game_id"], host["token"]])
    page.goto(f"{server.url}/#/g/{host['game_id']}")
    page.click("text=Remove it from this device")
    page.wait_for_selector("text=Create a game")
    assert saved_games(page) == {}
    a.close()
    b.close()


def test_signing_out_in_one_tab_reloads_the_others(auth_server, browser):
    ctx = browser.new_context()
    tab, other = ctx.new_page(), ctx.new_page()
    for page in (tab, other):
        fake_google(page)
    sign_in(tab, auth_server)
    other.goto(auth_server.url)
    other.wait_for_selector("text=Signed in as")
    other.evaluate("window.notReloaded = true")

    tab.click("text=Sign out")
    tab.wait_for_selector(".fake-gsi")
    other.wait_for_function("!window.notReloaded")
    other.wait_for_selector(".fake-gsi")  # signed out there too
    ctx.close()
