"""The time scheduler: applies due AP ticks, jury closes and time limits."""
from __future__ import annotations

import asyncio
import logging

from .hub import Hub

log = logging.getLogger("tank_tactics")


async def run_scheduler(hub: Hub) -> None:
    """Runs once immediately on boot, which catches up any AP occurrences missed while
    the server was down, then sleeps until the next due event or until a change wakes it.
    Ticks run in a worker thread, as they wait on the database."""
    svc = hub.service
    max_sleep = svc.cfg.scheduler_max_sleep
    while True:
        failed = False
        try:
            await asyncio.to_thread(svc.tick)
        except Exception:
            log.exception("scheduler tick failed")
            failed = True
        wait = svc.seconds_until_next_due()
        timeout = max_sleep if wait is None else min(max_sleep, max(0.05, wait + 0.01))
        if failed:
            timeout = max(timeout, 1.0)  # the tick is still due: don't spin while it can't be saved
        hub.wake.clear()
        try:
            await asyncio.wait_for(hub.wake.wait(), timeout)
        except TimeoutError:
            pass
