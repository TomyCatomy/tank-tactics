"""The player-facing rules (RULES.md and the in-app rules modal) agree with the engine."""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]


@pytest.mark.parametrize("doc", ["RULES.md", "public/index.html"])
def test_rules_never_promise_diagonal_moves(doc):
    # NOTES.md 37: moves are orthogonal only, and the engine refuses diagonals.
    text = (ROOT / doc).read_text(encoding="utf-8")
    assert "8 directions" not in text
    assert "up, down, left or right" in text
