"""A page whose loading finishes after the user has moved on must not draw over the new page, nor navigate away from it."""
from __future__ import annotations

from .test_sign_out import link_to, sign_in
from .test_ui import be_device_of, create_game, fake_google


def hold(page, pattern: str) -> list:
    """Hold back requests to `pattern` until the test lets them through with ``release``."""
    held = []
    page.route(pattern, lambda route: held.append(route))
    return held


def release(page, held: list) -> None:
    for _ in range(50):  # the route handler runs on Playwright's side: give it a moment to see the request
        if held:
            break
        page.wait_for_timeout(20)
    assert held, "the request was never made"
    held[0].continue_()
    page.wait_for_timeout(500)  # long enough for the late page to finish whatever it does next


def save_seat(page, player: dict) -> None:
    page.evaluate("([g, t]) => localStorage.setItem('tt.games', JSON.stringify({[g]: {token: t}}))",
                  [player["game_id"], player["token"]])


def go(page, hash_: str) -> None:
    page.evaluate("h => { location.hash = h; }", hash_)


def test_slow_home_page_does_not_draw_over_a_game_opened_meanwhile(server, page):
    host, _ = create_game(server)
    be_device_of(page, server, host)
    save_seat(page, host)
    held = hold(page, "**/api/defaults")
    page.goto(server.url)  # the home page waits for its defaults
    page.wait_for_selector(".spinner")
    go(page, f"#/g/{host['game_id']}")
    page.wait_for_selector(".game-code")
    release(page, held)
    assert page.locator(".home").count() == 0
    assert page.locator(".game-code").count() == 1


def test_slow_join_page_does_not_draw_over_a_game_opened_meanwhile(server, page):
    mine, _ = create_game(server)
    other = create_game(server, players=("Other host",))[0]
    be_device_of(page, server, mine)
    save_seat(page, mine)
    page.goto(server.url)
    page.wait_for_selector(".home")
    held = hold(page, f"**/api/games/{other['game_id']}")
    go(page, f"#/join/{other['game_id']}")  # the join page waits for the game's details
    page.wait_for_selector(".spinner")
    go(page, f"#/g/{mine['game_id']}")
    page.wait_for_selector(".game-code")
    release(page, held)
    assert page.locator("text=Join game").count() == 0
    assert page.locator(".game-code-id").inner_text() == mine["game_id"]


def test_slow_seat_claim_on_the_join_page_does_not_navigate_away_later(auth_server, page):
    bob = create_game(auth_server, players=("Host", "Bob"))[1]
    link_to(auth_server, bob, "sub-bob", "Bob")
    fake_google(page, ("sub-bob", "Bob"))
    sign_in(page, auth_server)
    page.evaluate("localStorage.removeItem('tt.games')")
    held = hold(page, f"**/api/me/games/{bob['game_id']}/claim")
    go(page, f"#/join/{bob['game_id']}")  # signed in: the join page first tries to reopen the account's seat
    page.wait_for_selector(".spinner")
    go(page, "#/")
    page.wait_for_selector(".home")
    release(page, held)
    assert page.evaluate("location.hash") == "#/"
    assert page.locator(".home").count() == 1


def test_slow_rejoin_link_does_not_open_the_game_after_leaving_it(server, page):
    host, bob = create_game(server)
    be_device_of(page, server, host)
    page.goto(server.url)
    page.wait_for_selector(".home")
    held = hold(page, f"**/api/games/{bob['game_id']}/take")
    go(page, f"#/g/{bob['game_id']}?t={bob['token']}")  # moving the tank here waits for the server
    page.wait_for_selector("text=Connecting…")
    go(page, "#/")
    page.wait_for_selector(".home")
    release(page, held)
    assert page.locator(".home").count() == 1
    assert page.locator(".game-code").count() == 0


def test_slow_rejoin_link_for_an_account_seat_does_not_draw_over_the_next_page(auth_server, page):
    host, bob = create_game(auth_server, players=("Host", "Bob"))
    link_to(auth_server, bob, "sub-bob", "Bob")  # the link now needs Bob's Google account
    be_device_of(page, auth_server, host)
    page.goto(auth_server.url)
    page.wait_for_selector(".home")
    held = hold(page, f"**/api/games/{bob['game_id']}/take")
    go(page, f"#/g/{bob['game_id']}?t={bob['token']}")
    page.wait_for_selector("text=Connecting…")
    go(page, "#/")
    page.wait_for_selector(".home")
    release(page, held)
    assert page.locator("text=This tank is on a Google account").count() == 0
    assert page.locator(".home").count() == 1
