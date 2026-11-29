"""Accounts and seat ownership: every seat belongs to one account, a Google one or a
device's anonymous one, and a seat token only works with that account's session.

The game service mixes these in; ``SeatIndex`` keeps the owners in memory.
"""
from __future__ import annotations

from .index import SeatIndex
from .linking import LinkingMixin
from .ownership import OwnershipMixin, not_yours
from .sessions import DEVICE_TTL, SessionsMixin


class AccountsMixin(SessionsMixin, OwnershipMixin, LinkingMixin):
    """Everything about accounts, for ``GameService``."""


__all__ = ["DEVICE_TTL", "AccountsMixin", "SeatIndex", "not_yours"]
