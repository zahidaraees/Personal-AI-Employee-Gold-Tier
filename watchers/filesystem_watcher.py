"""
Filesystem watcher – monitors the Vault/Inbox folder for new Markdown files
and emits a `file_created` WatcherEvent for each one.
"""

from __future__ import annotations

import time
from pathlib import Path
from queue import Queue

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent

from utils.logger import logger
from watchers.base_watcher import BaseWatcher, WatcherEvent
from config import VAULT_DIR

__all__ = ["FilesystemWatcher"]

WATCH_PATH = VAULT_DIR / "Inbox"


class _InboxHandler(FileSystemEventHandler):
    """watchdog event handler that forwards new .md files to the main queue."""

    def __init__(self, queue: Queue) -> None:
        super().__init__()
        self.queue = queue

    def on_created(self, event: FileCreatedEvent) -> None:  # type: ignore[override]
        if event.is_directory:
            return
        path = Path(event.src_path)
        if path.suffix.lower() == ".md":
            logger.info(f"[FilesystemWatcher] New file detected: {path.name}")
            self.queue.put(
                WatcherEvent(
                    source="filesystem",
                    event_type="file_created",
                    payload={"path": str(path), "name": path.name},
                )
            )


class FilesystemWatcher(BaseWatcher):
    """Watches Vault/Inbox for new Markdown files using watchdog."""

    def __init__(self, queue: Queue) -> None:
        super().__init__(queue)
        WATCH_PATH.mkdir(parents=True, exist_ok=True)

    def watch(self) -> None:
        handler = _InboxHandler(self.queue)
        observer = Observer()
        observer.schedule(handler, str(WATCH_PATH), recursive=False)
        observer.start()
        logger.info(f"[FilesystemWatcher] Watching {WATCH_PATH}")

        try:
            while not self._stop_event.is_set():
                time.sleep(1)
        finally:
            observer.stop()
            observer.join()
            logger.info("[FilesystemWatcher] Observer stopped.")
