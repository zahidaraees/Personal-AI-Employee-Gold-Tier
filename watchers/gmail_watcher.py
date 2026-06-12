"""
Gmail watcher – polls the Gmail API for new unread messages and emits
a `new_email` WatcherEvent for each one.

Gold Tier fix: seen_ids are persisted via core.memory so restart no longer
causes duplicate event processing.
"""

from __future__ import annotations

import time
from queue import Queue
from typing import List, Dict, Any

from utils.logger import logger
from utils.retry_handler import with_retry
from watchers.base_watcher import BaseWatcher
from config import GMAIL_CREDENTIALS_FILE, GMAIL_TOKEN_FILE, GMAIL_POLL_INTERVAL
from core.memory import memory

_MEMORY_NS = "gmail_seen_ids"

__all__ = ["GmailWatcher"]

# Optional import – fails gracefully if google libs are not installed
try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    _GOOGLE_AVAILABLE = True
except ImportError:
    _GOOGLE_AVAILABLE = False
    logger.warning("[GmailWatcher] Google API libraries not installed. Watcher will be inactive.")

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


class GmailWatcher(BaseWatcher):
    """Polls Gmail every `GMAIL_POLL_INTERVAL` seconds for new emails."""

    def __init__(self, queue: Queue) -> None:
        super().__init__(queue)
        self._service = None
        # Load persisted seen IDs so restarts don't re-process old emails
        self._seen_ids: set = memory.load_seen_ids(_MEMORY_NS)

    # ── Auth ─────────────────────────────────────────────────────────────────

    def _authenticate(self) -> None:
        if not _GOOGLE_AVAILABLE:
            return

        creds = None
        try:
            creds = Credentials.from_authorized_user_file(GMAIL_TOKEN_FILE, SCOPES)
        except FileNotFoundError:
            pass

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(GMAIL_CREDENTIALS_FILE, SCOPES)
                creds = flow.run_local_server(port=0)
            with open(GMAIL_TOKEN_FILE, "w") as token:
                token.write(creds.to_json())

        self._service = build("gmail", "v1", credentials=creds)
        logger.info("[GmailWatcher] Authenticated with Gmail API.")

    # ── Fetch ─────────────────────────────────────────────────────────────────

    @with_retry(max_attempts=3)
    def _fetch_unread(self) -> List[Dict[str, Any]]:
        if not self._service:
            return []

        result = (
            self._service.users()
            .messages()
            .list(userId="me", q="is:unread", maxResults=20)
            .execute()
        )
        messages = result.get("messages", [])

        emails = []
        for msg_meta in messages:
            msg_id = msg_meta["id"]
            if msg_id in self._seen_ids:
                continue

            msg = (
                self._service.users()
                .messages()
                .get(userId="me", id=msg_id, format="metadata",
                     metadataHeaders=["Subject", "From", "Date"])
                .execute()
            )

            headers = {h["name"]: h["value"] for h in msg["payload"]["headers"]}
            emails.append({
                "id": msg_id,
                "subject": headers.get("Subject", "(no subject)"),
                "from": headers.get("From", ""),
                "date": headers.get("Date", ""),
                "snippet": msg.get("snippet", ""),
            })
            self._seen_ids.add(msg_id)
            memory.add_seen_id(_MEMORY_NS, msg_id)  # persist immediately

        return emails

    # ── Main loop ─────────────────────────────────────────────────────────────

    def watch(self) -> None:
        self._authenticate()

        while not self._stop_event.is_set():
            try:
                emails = self._fetch_unread()
                for email in emails:
                    self.emit("new_email", email)
                    logger.info(f"[GmailWatcher] New email from {email['from']}: {email['subject']}")
            except Exception as exc:
                logger.error(f"[GmailWatcher] Error fetching emails: {exc}")

            self._stop_event.wait(GMAIL_POLL_INTERVAL)
