"""Signing in takes over the games on this device; signing out leaves nothing of the player's behind."""
from __future__ import annotations

from .test_ui import create_game, fake_google, open_as, open_create_form, visible_text


def sign_in(page, server) -> None:
    page.goto(server.url)
    page.click(".fake-gsi")
    page.wait_for_selector("text=Signed in as")


def stored(page) -> dict:
    return page.evaluate("({local: Object.keys(localStorage), session: sessionStorage.length})")


def device_token(page) -> str | None:
    return page.evaluate("JSON.parse(localStorage.getItem('tt.device'))?.token ?? null")


def test_sign_in_links_device_games_and_sign_out_wipes_the_device(auth_server, browser):
    ctx = browser.new_context()
    page = ctx.new_page()
    fake_google(page)
    # A game created before signing in, plus one opened from a rejoin link.
    page.goto(auth_server.url)
    page.wait_for_selector(".fake-gsi")
    open_create_form(page)
    page.fill(".home input[autocomplete=nickname]", "Ann")
    page.click("text=Create game")
    page.wait_for_selector(".game-code")
    made = page.locator(".game-code-id").inner_text().strip()
    other = create_game(auth_server, players=("Host", "Ann2"))[1]
    open_as(page, auth_server, other, own=False)  # its rejoin link moves it to this device
    page.evaluate("sessionStorage.setItem('x', '1')")
    old_device = device_token(page)

    sign_in(page, auth_server)
    user_id = page.evaluate("JSON.parse(localStorage.getItem('tt.session')).user.id")
    assert {g["game_id"] for g in auth_server.service.user_games(user_id)} == {made, other["game_id"]}

    page.click("text=Sign out")  # everything is on the account: no question asked
    page.wait_for_selector(".fake-gsi")
    assert made not in visible_text(page, "#app") and other["game_id"] not in visible_text(page, "#app")
    # Nothing is left but the new device account the page starts with.
    assert stored(page) == {"local": ["tt.device"], "session": 0}
    assert device_token(page) not in (None, old_device)

    # Signing in again brings both games back.
    sign_in(page, auth_server)
    page.wait_for_selector(f".plist li:has-text('{made}')")
    assert other["game_id"] in visible_text(page, ".home-games")
    ctx.close()


def link_to(server, player, sub, name) -> None:
    """Move this player's seat to the Google account `sub`, as signing in on the player's device would."""
    server.service.sign_in(sub, name, [player["session"]])


def test_sign_out_warns_about_games_the_account_cant_hold(auth_server, browser):
    # Ann's account already has a seat in this game, so a second seat here (debug local seats,
    # say) can't be linked to it and would be lost.
    host, seat2 = create_game(auth_server, players=("Ann", "Seat 2"))
    link_to(auth_server, host, "sub-ann", "Ann")
    gid = host["game_id"]

    ctx = browser.new_context()
    page = ctx.new_page()
    fake_google(page)  # signs in as Ann
    open_as(page, auth_server, seat2)
    sign_in(page, auth_server)

    messages = []
    page.once("dialog", lambda d: (messages.append(d.message), d.dismiss()))
    page.click("text=Sign out")
    page.wait_for_timeout(300)
    assert messages and "saved to your account" in messages[0] and gid in messages[0]
    assert page.locator(".account button:has-text('Sign out')").count() == 1  # cancelled: still signed in, game still here
    assert gid in visible_text(page, ".home-games")

    page.once("dialog", lambda d: d.accept())
    page.click("text=Sign out")
    page.wait_for_selector(".fake-gsi")
    assert page.locator(".home-games").count() == 0
    assert stored(page)["local"] == ["tt.device"]
    ctx.close()
