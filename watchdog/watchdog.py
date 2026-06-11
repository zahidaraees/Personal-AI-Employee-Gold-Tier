"""
Watchdog – monitors the health of all running watcher threads and
restarts any that have died unexpectedly.
"""

from __future__ import annotations

import time
import threading
from queue import Queue
from typing import List

from config import WATCHDOG_HEALTH_INTERVAL
from utils.logger import logger
from watchers.base_watcher import BaseWatcher

__all__ = ["Watchdog"]


class Watchdog:
    """
    Periodically checks that every registered watcher thread is still alive.
    If a watcher has died it is restarted automatically.
    """

    def __init__(self, watchers: List[BaseWatcher], queue: Queue) -> None:
        self._watchers = watchers
        self._queue = queue
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def start(self) -> None:
        logger.info("[Watchdog] Starting health monitor.")
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="Watchdog"
        )
        self._thread.start()

    def stop(self) -> None:
        logger.info("[Watchdog] Stopping health monitor.")
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=10)

    # ── Main loop ─────────────────────────────────────────────────────────────

    def _run(self) -> None:
        while not self._stop_event.is_set():
            self._check_health()
            self._stop_event.wait(WATCHDOG_HEALTH_INTERVAL)

    def _check_health(self) -> None:
        for watcher in self._watchers:
            thread = watcher._thread
            name = watcher.__class__.__name__

            if thread is None or not thread.is_alive():
                logger.warning(f"[Watchdog] {name} is down. Restarting...")
                try:
                    watcher._stop_event.clear()
                    watcher.start()
                    logger.info(f"[Watchdog] {name} restarted successfully.")
                except Exception as exc:
                    logger.error(f"[Watchdog] Failed to restart {name}: {exc}")
            else:
                logger.debug(f"[Watchdog] {name} is healthy.")
