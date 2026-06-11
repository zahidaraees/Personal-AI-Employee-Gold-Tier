"""
Abstract base class for all watchers.
Each watcher runs in its own thread and pushes events to a shared queue.
"""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from queue import Queue
from typing import Any, Dict

from utils.logger import logger

__all__ = ["BaseWatcher", "WatcherEvent"]


class WatcherEvent:
    """A normalised event emitted by any watcher."""

    def __init__(self, source: str, event_type: str, payload: Dict[str, Any]) -> None:
        self.source = source        # e.g. "gmail", "filesystem", "whatsapp"
        self.event_type = event_type  # e.g. "new_email", "file_created"
        self.payload = payload

    def __repr__(self) -> str:
        return f"WatcherEvent(source={self.source!r}, type={self.event_type!r})"


class BaseWatcher(ABC):
    """
    All watchers must inherit from this class and implement `watch()`.

    The `watch()` method should run indefinitely (or until `self._stop_event`
    is set) and put `WatcherEvent` objects on `self.queue`.
    """

    def __init__(self, queue: Queue) -> None:
        self.queue = queue
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    # ── Lifecycle ────────────────────────────────────────────────────────────

    def start(self) -> None:
        """Spawn the watcher on a background daemon thread."""
        logger.info(f"[{self.__class__.__name__}] Starting watcher.")
        self._thread = threading.Thread(target=self._run, daemon=True, name=self.__class__.__name__)
        self._thread.start()

    def stop(self) -> None:
        """Signal the watcher to stop and wait for the thread to finish."""
        logger.info(f"[{self.__class__.__name__}] Stopping watcher.")
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=10)

    def _run(self) -> None:
        """Internal entry-point; wraps `watch()` with error logging."""
        try:
            self.watch()
        except Exception as exc:
            logger.exception(f"[{self.__class__.__name__}] Unhandled error: {exc}")

    # ── Interface ─────────────────────────────────────────────────────────────

    @abstractmethod
    def watch(self) -> None:
        """
        Main loop. Must respect `self._stop_event.is_set()` to exit cleanly.
        Push events with: `self.queue.put(WatcherEvent(...))`
        """

    # ── Helpers ───────────────────────────────────────────────────────────────

    def emit(self, event_type: str, payload: Dict[str, Any]) -> None:
        """Convenience method to create and enqueue an event."""
        source = self.__class__.__name__.lower().replace("watcher", "")
        event = WatcherEvent(source=source, event_type=event_type, payload=payload)
        self.queue.put(event)
        logger.debug(f"[{self.__class__.__name__}] Emitted: {event}")
