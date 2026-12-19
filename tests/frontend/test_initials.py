"""Tank initials (on the board and in the player chips) for names beyond plain ASCII letters.

Taking ``word[0]`` gave half of a surrogate pair for a name starting with an emoji or another
character outside the Basic Multilingual Plane, which rendered as "�".
"""
from __future__ import annotations

import httpx

from ..support import seat_auth
from .test_ui import create_game, open_as

CASES = [
    ("Bob Smith", "BS"),
    ("alice", "A"),
    ("  Bob  Smith ", "BS"),
    ("", "?"),
    ("   ", "?"),
    ("\U0001F525 Bob", "\U0001F525B"),
    ("\U0001F438", "\U0001F438"),
    ("\U0001F438\U0001F525", "\U0001F438"),
    ("\U0001D4D9ane Doe", "\U0001D4D9D"),
    ("\U0001F1EE\U0001F1F1 Dan", "\U0001F1EE\U0001F1F1D"),  # a flag is two code points
    ("\U0001F44D\U0001F3FD Ok", "\U0001F44D\U0001F3FDO"),  # skin-tone modifier
    ("\U0001F468‍\U0001F469‍\U0001F467 Fam", "\U0001F468‍\U0001F469‍\U0001F467F"),  # ZWJ family
    ("émile zola", "ÉZ"),  # combining accent stays with its letter
    ("דני כהן", "דכ"),  # Hebrew
    ("Anna Maria Lopez", "AM"),
]


def test_initials_table(server, page):
    page.goto(f"{server.url}/")
    got = page.evaluate(
        "async (names) => { const { initials } = await import('/static/js/format.js');"
        " return names.map(initials); }",
        [name for name, _ in CASES],
    )
    assert got == [want for _, want in CASES]


def has_lone_surrogate(text: str) -> bool:
    return "�" in text or any(0xD800 <= ord(c) <= 0xDFFF for c in text)


def test_emoji_name_initials_on_board_and_player_chips(server, page):
    host, _ = create_game(server, players=("\U0001F525 Host", "\U0001F438"))
    with httpx.Client(base_url=server.url) as c:
        r = c.post(f"/api/games/{host['game_id']}/start", headers=seat_auth(host))
        assert r.status_code == 200, r.text
    open_as(page, server, host)
    page.wait_for_selector("svg.board .tank-label")
    labels = page.locator("svg.board .tank-label").all_text_contents()
    assert sorted(labels) == sorted(["\U0001F525H", "\U0001F438"]), labels

    page.get_by_text("Players", exact=True).click()
    page.locator(".plist li .sw").first.wait_for()
    chips = page.locator(".plist li .sw").all_text_contents()
    assert sorted(chips) == sorted(["\U0001F525H", "\U0001F438"]), chips
    assert not any(has_lone_surrogate(t) for t in labels + chips)
