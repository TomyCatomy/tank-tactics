"""A game on a Google account only exists on sessions signed in to that account."""
from __future__ import annotations

from .test_sign_out import link_to, sign_in
from .test_ui import create_game, fake_google, open_as, visible_text


def saved_games(page) -> dict:
    return page.evaluate("JSON.parse(localStorage.getItem('tt.games') || '{}')")


def test_signed_out_device_forgets_a_game_once_its_seat_is_on_an_account(auth_server, page):
    host, bob = create_game(auth_server, players=("Host", "Bob"))
    open_as(page, auth_server, bob)
    page.goto(auth_server.url)
    page.wait_for_selector(f".home-games li:has-text('{bob['game_id']}')")
    link_to(auth_server, bob, "sub-bob", "Bob")  # Bob signs in somewhere else
    page.reload()
    page.wait_for_selector("text=Create a game")
    assert page.locator(".home-games").count() == 0 and saved_games(page) == {}


def test_rejoin_link_for_an_account_seat_needs_that_account(auth_server, browser):
    bob = create_game(auth_server, players=("Host", "Bob"))[1]
    link_to(auth_server, bob, "sub-bob", "Bob")
    url = f"{auth_server.url}/#/g/{bob['game_id']}?t={bob['token']}"
    for user, notice in [(None, "Sign in with the Google account"), (("sub-ann", "Ann"), "different Google account")]:
        ctx = browser.new_context()
        page = ctx.new_page()
        fake_google(page, user or ("sub-ann", "Ann"))
        if user:
            sign_in(page, auth_server)
        page.goto(url)
        page.wait_for_selector("text=This tank is on a Google account")
        assert notice in visible_text(page, "#app")
        assert "?t=" not in page.url and saved_games(page) == {}
        ctx.close()

    # Signed in as Bob, the same link opens the game.
    ctx = browser.new_context()
    page = ctx.new_page()
    fake_google(page, ("sub-bob", "Bob"))
    sign_in(page, auth_server)
    page.goto(url)
    page.wait_for_selector(".game-code")
    ctx.close()


def test_signing_in_drops_another_accounts_games(auth_server, page):
    fake_google(page)  # Ann
    bob = create_game(auth_server, players=("Host", "Bob"))[1]
    open_as(page, auth_server, bob)
    link_to(auth_server, bob, "sub-bob", "Bob")
    sign_in(page, auth_server)
    assert bob["game_id"] not in visible_text(page, "#app") and saved_games(page) == {}


def test_an_expired_sign_in_takes_the_accounts_games_with_it(auth_server, page):
    fake_google(page)
    host = create_game(auth_server, players=("Ann",))[0]
    open_as(page, auth_server, host)
    sign_in(page, auth_server)  # links the game to Ann
    page.wait_for_selector(f".home-games li:has-text('{host['game_id']}')")
    auth_server.service.sign_out(page.evaluate("JSON.parse(localStorage.getItem('tt.session')).token"))
    page.reload()
    page.wait_for_selector(".fake-gsi")
    assert page.locator(".home-games").count() == 0 and saved_games(page) == {}
