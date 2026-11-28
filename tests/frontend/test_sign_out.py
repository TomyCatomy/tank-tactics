"""Signing in takes over the games on this device; signing out leaves nothing of the player's behind."""
from __future__ import annotations

from .test_ui import create_game, fake_google, open_as, open_create_form, visible_text


def sign_in(page, server) -> None:
    page.goto(server.url)
    page.click(".fake-gsi")
    page.wait_for_selector("text=Signed in as")


def stored(page) -> dict:
    return page.evaluate("({local: localStorage.length, session: sessionStorage.length})")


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
    open_as(page, auth_server, other)
    page.evaluate("sessionStorage.setItem('x', '1')")

    sign_in(page, auth_server)
    user_id = page.evaluate("JSON.parse(localStorage.getItem('tt.session')).user.id")
    assert {g["game_id"] for g in auth_server.service.user_games(user_id)} == {made, other["game_id"]}

    page.click("text=Sign out")  # everything is on the account: no question asked
    page.wait_for_selector(".fake-gsi")
    assert made not in visible_text(page, "#app") and other["game_id"] not in visible_text(page, "#app")
    assert stored(page) == {"local": 0, "session": 0}

    # Signing in again brings both games back.
    sign_in(page, auth_server)
    page.wait_for_selector(f".plist li:has-text('{made}')")
    assert other["game_id"] in visible_text(page, ".home-games")
    ctx.close()


def test_sign_out_warns_about_games_another_account_holds(auth_server, browser):
    # Bob's seat is linked to Bob's account, but this device also holds its token.
    bob = create_game(auth_server, players=("Host", "Bob"))[1]
    bob_account = auth_server.service.sign_in("sub-bob", "Bob")
    auth_server.service.link_seats(bob_account["user"]["id"], [bob["token"]])

    ctx = browser.new_context()
    page = ctx.new_page()
    fake_google(page)  # signs in as Ann
    open_as(page, auth_server, bob)
    sign_in(page, auth_server)

    messages = []
    page.once("dialog", lambda d: (messages.append(d.message), d.dismiss()))
    page.click("text=Sign out")
    page.wait_for_timeout(300)
    assert messages and "saved to your account" in messages[0] and bob["game_id"] in messages[0]
    assert page.locator(".account button:has-text('Sign out')").count() == 1  # cancelled: still signed in, game still here
    assert bob["game_id"] in visible_text(page, ".home-games")

    page.once("dialog", lambda d: d.accept())
    page.click("text=Sign out")
    page.wait_for_selector(".fake-gsi")
    assert page.locator(".home-games").count() == 0
    assert stored(page)["local"] == 0
    ctx.close()
