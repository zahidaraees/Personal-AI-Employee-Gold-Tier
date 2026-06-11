"""
Orchestrator – the main entry point for the Personal AI Employee.

Starts all watchers, the watchdog, and the MCP server, then sits in a
loop consuming events from the shared queue and routing them to the
appropriate skill.
"""

from __future__ import annotations

import asyncio
import signal
import sys
import threading
from queue import Queue, Empty
from typing import Dict, Any

from utils.logger import logger
from config import VAULT_DIR
from watchers.gmail_watcher import GmailWatcher
from watchers.filesystem_watcher import FilesystemWatcher
from watchers.whatsapp_watcher import WhatsAppWatcher
from watchers.base_watcher import WatcherEvent
from watchdog.watchdog import Watchdog
from skills.process_task import process_task
from skills.plan_generator import generate_plan
from skills.dashboard_updater import update_dashboard
from skills.approval_manager import request_approval
from skills.linkedin_post import draft_linkedin_post
from mcp.mcp_server import start_mcp_server

# ── Shared event queue ────────────────────────────────────────────────────────
event_queue: Queue[WatcherEvent] = Queue()


# ── Action router ─────────────────────────────────────────────────────────────

def route_action(decision: Dict[str, Any], event: WatcherEvent) -> None:
    """
    Execute the action chosen by process_task().
    """
    action = decision.get("action", "log_only")
    details = decision.get("details", {})
    summary = decision.get("summary", "")

    logger.info(f"[orchestrator] Routing action: {action}")

    if action == "log_only":
        logger.info(f"[orchestrator] Log only – {summary}")

    elif action == "create_plan":
        generate_plan(task_description=summary, context=details)
        update_dashboard()

    elif action == "update_dashboard":
        update_dashboard(extra_notes=[summary])

    elif action == "draft_linkedin_post":
        draft_linkedin_post(
            topic=details.get("topic", summary),
            key_points=details.get("key_points", ""),
        )

    elif action == "request_approval":
        original = decision.get("original_action", action)
        request_approval(action=original, details=details)
        update_dashboard()

    else:
        logger.warning(f"[orchestrator] Unknown action '{action}' – logging only.")


# ── Event consumer loop ───────────────────────────────────────────────────────

def consume_events(stop_event: threading.Event) -> None:
    """Drain the queue and process each event."""
    logger.info("[orchestrator] Event consumer started.")
    while not stop_event.is_set():
        try:
            event: WatcherEvent = event_queue.get(timeout=1)
            logger.info(f"[orchestrator] Received event: {event}")
            decision = process_task(event)
            route_action(decision, event)
            event_queue.task_done()
        except Empty:
            continue
        except Exception as exc:
            logger.exception(f"[orchestrator] Error processing event: {exc}")

    logger.info("[orchestrator] Event consumer stopped.")


# ── MCP server thread ─────────────────────────────────────────────────────────

def run_mcp_server() -> None:
    """Run the async MCP server in its own thread with its own event loop."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(start_mcp_server())
    finally:
        loop.close()


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    logger.info("=" * 60)
    logger.info("  Personal AI Employee — Starting up")
    logger.info("=" * 60)

    # Ensure Vault directories exist
    for folder in [
        "Inbox", "Needs_Action", "Done", "Plans", "Logs",
        "Pending_Approval", "Approved", "Rejected",
        "Briefings", "SocialMedia/LinkedInDrafts",
    ]:
        (VAULT_DIR / folder).mkdir(parents=True, exist_ok=True)

    # Initial dashboard render
    update_dashboard()

    # ── Watchers ──────────────────────────────────────────────────────────────
    watchers = [
        GmailWatcher(event_queue),
        FilesystemWatcher(event_queue),
        WhatsAppWatcher(event_queue),
    ]
    for w in watchers:
        w.start()

    # ── Watchdog ──────────────────────────────────────────────────────────────
    watchdog = Watchdog(watchers, event_queue)
    watchdog.start()

    # ── MCP server ────────────────────────────────────────────────────────────
    mcp_thread = threading.Thread(target=run_mcp_server, daemon=True, name="MCPServer")
    mcp_thread.start()

    # ── Event consumer ────────────────────────────────────────────────────────
    stop_event = threading.Event()

    def _shutdown(signum, frame):
        logger.info("[orchestrator] Shutdown signal received.")
        stop_event.set()
        for w in watchers:
            w.stop()
        watchdog.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    consume_events(stop_event)


if __name__ == "__main__":
    main()
