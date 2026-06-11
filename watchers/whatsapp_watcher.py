"""
WhatsApp watcher – polls a WhatsApp Business API endpoint for new inbound
messages and emits a `new_whatsapp_message` WatcherEvent for each one.
"""

from __future__ import annotations

import time
from queue import Queue
from typing import List, Dict, Any

import httpx

from utils.logger import logger
from utils.retry_handler import with_retry
from watchers.base_watcher import BaseWatcher
from config import WHATSAPP_API_URL, WHATSAPP_API_TOKEN, WHATSAPP_POLL_INTERVAL

__all__ = ["WhatsAppWatcher"]


class WhatsAppWatcher(BaseWatcher):
    """Polls the WhatsApp API for new inbound messages."""

    def __init__(self, queue: Queue) -> None:
        super().__init__(queue)
        self._seen_ids: set[str] = set()
        self._headers = {
            "Authorization": f"Bearer {WHATSAPP_API_TOKEN}",
            "Content-Type": "application/json",
        }

    @with_retry(max_attempts=3, exceptions=(httpx.HTTPError, httpx.TimeoutException))
    def _fetch_messages(self) -> List[Dict[str, Any]]:
        """Retrieve unread/new messages from the WhatsApp API."""
        if not WHATSAPP_API_URL:
            return []

        with httpx.Client(timeout=10) as client:
            response = client.get(
                f"{WHATSAPP_API_URL}/messages",
                headers=self._headers,
                params={"status": "received"},
            )
            response.raise_for_status()
            return response.json().get("messages", [])

    def watch(self) -> None:
        if not WHATSAPP_API_URL:
            logger.warning("[WhatsAppWatcher] WHATSAPP_API_URL not set. Watcher inactive.")
            return

        logger.info("[WhatsAppWatcher] Starting poll loop.")

        while not self._stop_event.is_set():
            try:
                messages = self._fetch_messages()
                for msg in messages:
                    msg_id = msg.get("id", "")
                    if msg_id in self._seen_ids:
                        continue
                    self._seen_ids.add(msg_id)
                    self.emit("new_whatsapp_message", msg)
                    logger.info(f"[WhatsAppWatcher] New message from {msg.get('from', '?')}")
            except Exception as exc:
                logger.error(f"[WhatsAppWatcher] Error polling messages: {exc}")

            self._stop_event.wait(WHATSAPP_POLL_INTERVAL)
