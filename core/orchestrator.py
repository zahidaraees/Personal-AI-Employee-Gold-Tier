"""
core/orchestrator.py — Gold Tier entry point.

Upgrades from Silver:
- Persistent memory (seen IDs survive restarts).
- Persistent task queue (graceful degradation when APIs fail).
- Sunday-night CEO briefing scheduler.
- Closed approval loop (Vault/Approved/ watcher → auto re-execute).
- Multi-platform social media routing (FB, IG, Twitter).
- Xero accounting integration.
- --dry-run / sandbox mode.
- Full tools_router + executor pipeline.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import signal
import sys
import threading
from queue import Queue, Empty
from typing import Dict, Any, List

import schedule
import time

from utils.logger import logger
from config import VAULT_DIR

# ── Core imports ──────────────────────────────────────────────────────────────
from core.memory import memory
from core.tools_router import route_action, DRY_RUN, register_tool
from core.planner import create_execution_plan
from core.executor import Executor

# ── Watchers ──────────────────────────────────────────────────────────────────
from watchers.gmail_watcher import GmailWatcher
from watchers.filesystem_watcher import FilesystemWatcher
from watchers.whatsapp_watcher import WhatsAppWatcher
from watchers.base_watcher import WatcherEvent

# ── Watchdog ──────────────────────────────────────────────────────────────────
from watchdog.watchdog import Watchdog

# ── Skills ────────────────────────────────────────────────────────────────────
from skills.process_task import process_task
from skills.plan_generator import generate_plan
from skills.dashboard_updater import update_dashboard
from skills.approval_manager import request_approval, check_approval_status, ApprovalStatus
from skills.linkedin_post import draft_linkedin_post

# ── Social media skills (Gold Tier) ───────────────────────────────────────────
from skills.social_media import (
    draft_facebook_post,
    draft_instagram_post,
    draft_twitter_post,
    post_weekly_social_summary,
)
from skills.social_publisher import create_and_queue_post, process_approved_social_posts

# ── Audit ─────────────────────────────────────────────────────────────────────
from audit.business_audit import run_business_audit
from audit.subscription_analyzer import analyze_subscriptions
from audit.ceo_briefing import generate_ceo_briefing

# ── Xero ─────────────────────────────────────────────────────────────────────
from integrations.xero_client import sync_xero_accounts, send_xero_invoice

# ── MCP ───────────────────────────────────────────────────────────────────────
from mcp.mcp_server import start_mcp_server

# ── Shared event queue ────────────────────────────────────────────────────────
event_queue: Queue[WatcherEvent] = Queue()


# ── Tool registration ─────────────────────────────────────────────────────────

def _register_all_tools() -> None:
    """Wire every skill into the tools_router registry."""

    def _log_only(decision, event):
        logger.info(f"[log_only] {decision.get('summary', '')}")

    def _create_plan(decision, event):
        generate_plan(
            task_description=decision.get("summary", ""),
            context=decision.get("details", {}),
        )
        update_dashboard()

    def _update_dashboard(decision, event):
        update_dashboard(extra_notes=[decision.get("summary", "")])

    def _draft_linkedin(decision, event):
        details = decision.get("details", {})
        draft_linkedin_post(
            topic=details.get("topic", decision.get("summary", "")),
            key_points=details.get("key_points", ""),
        )

    def _draft_facebook(decision, event):
        details = decision.get("details", {})
        draft_facebook_post(
            topic=details.get("topic", decision.get("summary", "")),
            key_points=details.get("key_points", ""),
        )

    def _draft_instagram(decision, event):
        details = decision.get("details", {})
        draft_instagram_post(
            topic=details.get("topic", decision.get("summary", "")),
            key_points=details.get("key_points", ""),
        )

    def _draft_twitter(decision, event):
        details = decision.get("details", {})
        draft_twitter_post(
            topic=details.get("topic", decision.get("summary", "")),
            key_points=details.get("key_points", ""),
        )

    def _request_approval(decision, event):
        original = decision.get("original_action", decision.get("action"))
        request_approval(action=original, details=decision.get("details", {}))
        update_dashboard()

    def _run_audit(decision, event):
        run_business_audit()

    def _analyze_subs(decision, event):
        analyze_subscriptions()

    def _xero_invoice(decision, event):
        details = decision.get("details", {})
        send_xero_invoice(
            contact_name=details.get("contact_name", ""),
            line_items=details.get("line_items", []),
            due_date=details.get("due_date", ""),
        )

    def _xero_sync(decision, event):
        sync_xero_accounts()

    def _ceo_briefing(decision, event):
        generate_ceo_briefing()

    def _queue_social_post(decision, event):
        details = decision.get("details", {})
        create_and_queue_post(
            topic=details.get("topic", decision.get("summary", "Business Update")),
            post_type=details.get("post_type", "marketing"),
            key_points=details.get("key_points", ""),
            platforms=details.get("platforms", None),
        )

    register_tool("log_only", _log_only)
    register_tool("create_plan", _create_plan)
    register_tool("update_dashboard", _update_dashboard)
    register_tool("draft_linkedin_post", _draft_linkedin)
    register_tool("draft_facebook_post", _draft_facebook)
    register_tool("draft_instagram_post", _draft_instagram)
    register_tool("draft_twitter_post", _draft_twitter)
    register_tool("request_approval", _request_approval)
    register_tool("run_business_audit", _run_audit)
    register_tool("analyze_subscriptions", _analyze_subs)
    register_tool("send_xero_invoice", _xero_invoice)
    register_tool("sync_xero_accounts", _xero_sync)
    register_tool("generate_ceo_briefing", _ceo_briefing)
    register_tool("queue_social_post", _queue_social_post)


# ── Approved-task re-executor ─────────────────────────────────────────────────

def _watch_approved_dir(stop_event: threading.Event) -> None:
    """
    Close the approval loop: poll Vault/Approved/ and re-execute any
    tasks that were approved since last check.
    Also processes POST_*.md files via the social publisher pipeline.
    """
    APPROVED_DIR = VAULT_DIR / "Approved"
    DONE_DIR = VAULT_DIR / "Done"
    APPROVED_DIR.mkdir(parents=True, exist_ok=True)
    DONE_DIR.mkdir(parents=True, exist_ok=True)

    seen: set = set()

    while not stop_event.is_set():
        try:
            # ── Process approved social posts first ───────────────────────────
            try:
                published = process_approved_social_posts()
                if published:
                    logger.info(f"[approval_loop] Published {len(published)} social post(s).")
            except Exception as exc:
                logger.error(f"[approval_loop] Social post processing error: {exc}")

            # ── Process all other approved tasks ──────────────────────────────
            for md_file in APPROVED_DIR.glob("*.md"):
                if md_file.name in seen:
                    continue
                # Social posts handled above -- skip here
                if md_file.name.startswith("POST_"):
                    continue
                seen.add(md_file.name)
                logger.info(f"[approval_loop] Re-executing approved task: {md_file.name}")
                try:
                    import frontmatter  # type: ignore
                    post = frontmatter.load(str(md_file))
                    action = post.get("action", "log_only")
                    details = dict(post.metadata)
                    decision = {
                        "action": action,
                        "summary": f"Re-executing approved: {action}",
                        "details": details,
                    }
                    route_action(decision, event=None)
                    (DONE_DIR / md_file.name).write_text(
                        md_file.read_text(encoding="utf-8"), encoding="utf-8"
                    )
                    md_file.unlink()
                    logger.info(f"[approval_loop] Task {md_file.name} moved to Done.")
                except Exception as exc:
                    logger.error(f"[approval_loop] Error re-executing {md_file.name}: {exc}")
        except Exception as exc:
            logger.error(f"[approval_loop] Poll error: {exc}")
        stop_event.wait(15)


# ── Scheduler ─────────────────────────────────────────────────────────────────

def _setup_scheduler() -> None:
    """Register all scheduled tasks."""

    # Sunday 21:00 — CEO briefing
    schedule.every().sunday.at("21:00").do(_scheduled_ceo_briefing)
    logger.info("[scheduler] CEO briefing scheduled: Sunday 21:00")

    # Monday 08:00 — Xero account sync
    schedule.every().monday.at("08:00").do(sync_xero_accounts)
    logger.info("[scheduler] Xero sync scheduled: Monday 08:00")

    # Every Friday 17:00 — weekly social summary
    schedule.every().friday.at("17:00").do(post_weekly_social_summary)
    logger.info("[scheduler] Weekly social summary scheduled: Friday 17:00")

    # Every Monday 09:00 — generate weekly social performance summaries
    schedule.every().monday.at("09:00").do(_scheduled_social_summaries)
    logger.info("[scheduler] Social summaries scheduled: Monday 09:00")

    # Daily 07:00 — dashboard refresh
    schedule.every().day.at("07:00").do(update_dashboard)
    logger.info("[scheduler] Dashboard refresh scheduled: daily 07:00")

    # Every 30 minutes — drain persistent task queue
    schedule.every(30).minutes.do(_drain_persistent_queue)
    logger.info("[scheduler] Queue drain scheduled: every 30 min")


def _scheduled_ceo_briefing() -> None:
    logger.info("[scheduler] Triggering Sunday CEO briefing...")
    try:
        generate_ceo_briefing()
    except Exception as exc:
        logger.error(f"[scheduler] CEO briefing failed: {exc}")


def _scheduled_social_summaries() -> None:
    """Generate weekly summaries for all three platforms every Monday."""
    logger.info("[scheduler] Generating weekly social media summaries...")
    from integrations.facebook_client import generate_facebook_summary
    from integrations.instagram_client import generate_instagram_summary
    from integrations.twitter_client import generate_twitter_summary
    for fn, name in [
        (generate_facebook_summary, "Facebook"),
        (generate_instagram_summary, "Instagram"),
        (generate_twitter_summary, "Twitter"),
    ]:
        try:
            fn(period="weekly")
        except Exception as exc:
            logger.error(f"[scheduler] {name} weekly summary failed: {exc}")


def _drain_persistent_queue() -> None:
    """Re-inject any persisted (failed) tasks back into the event queue."""
    tasks = memory.dequeue_tasks()
    for task in tasks:
        synthetic_event = WatcherEvent(
            source="persistent_queue",
            event_type=task.get("action", "queued_task"),
            payload=task,
        )
        event_queue.put(synthetic_event)
        logger.info(f"[scheduler] Re-queued persisted task: {task.get('id', 'unknown')}")


def _run_scheduler(stop_event: threading.Event) -> None:
    """Run schedule loop in its own thread."""
    while not stop_event.is_set():
        schedule.run_pending()
        stop_event.wait(60)


# ── Event consumer loop ───────────────────────────────────────────────────────

def consume_events(stop_event: threading.Event) -> None:
    logger.info("[orchestrator] Event consumer started.")
    while not stop_event.is_set():
        try:
            event: WatcherEvent = event_queue.get(timeout=1)
            logger.info(f"[orchestrator] Event received: {event}")
            try:
                decision = process_task(event)
                route_action(decision, event)
            except Exception as exc:
                logger.exception(f"[orchestrator] Processing error: {exc}")
                # Persist failed events for later retry
                memory.enqueue_task({
                    "id": f"failed_{event.event_type}",
                    "action": "log_only",
                    "description": f"Failed to process: {exc}",
                    "payload": str(event.payload),
                })
            finally:
                event_queue.task_done()
        except Empty:
            continue

    logger.info("[orchestrator] Event consumer stopped.")


# ── MCP server thread ─────────────────────────────────────────────────────────

def _run_mcp_server() -> None:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(start_mcp_server())
    finally:
        loop.close()


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Personal AI Employee — Gold Tier")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Sandbox mode: log all actions without executing them."
    )
    parser.add_argument(
        "--briefing", action="store_true",
        help="Immediately generate a CEO briefing and exit."
    )
    parser.add_argument(
        "--audit", action="store_true",
        help="Run business audit immediately and exit."
    )
    args = parser.parse_args()

    # Allow CLI flag to override env var
    if args.dry_run:
        os.environ["DRY_RUN"] = "true"
        logger.warning("=" * 60)
        logger.warning("  SANDBOX MODE — DRY RUN — no real actions will execute")
        logger.warning("=" * 60)

    logger.info("=" * 60)
    logger.info("  Personal AI Employee — Gold Tier — Starting up")
    logger.info("=" * 60)

    # Ensure all Vault directories exist
    for folder in [
        "Inbox", "Needs_Action", "Done", "Plans", "Plans/Reports",
        "Logs", "Pending_Approval", "Approved", "Rejected",
        "Briefings", "SocialMedia/LinkedInDrafts",
        "SocialMedia/FacebookDrafts", "SocialMedia/InstagramDrafts",
        "SocialMedia/TwitterDrafts", ".memory",
    ]:
        (VAULT_DIR / folder).mkdir(parents=True, exist_ok=True)

    # Register all tools
    _register_all_tools()

    # One-shot modes
    if args.briefing:
        generate_ceo_briefing()
        return
    if args.audit:
        run_business_audit()
        analyze_subscriptions()
        return

    # Initial renders
    update_dashboard()
    sync_xero_accounts()

    stop_event = threading.Event()

    # ── Watchers ──────────────────────────────────────────────────────────────
    watchers = [
        GmailWatcher(event_queue),
        FilesystemWatcher(event_queue),
        WhatsAppWatcher(event_queue),
    ]
    for w in watchers:
        w.start()

    # ── Watchdog ──────────────────────────────────────────────────────────────
    watchdog_monitor = Watchdog(watchers, event_queue)
    watchdog_monitor.start()

    # ── Approval loop ─────────────────────────────────────────────────────────
    approval_thread = threading.Thread(
        target=_watch_approved_dir, args=(stop_event,),
        daemon=True, name="ApprovalLoop"
    )
    approval_thread.start()

    # ── Scheduler ─────────────────────────────────────────────────────────────
    _setup_scheduler()
    scheduler_thread = threading.Thread(
        target=_run_scheduler, args=(stop_event,),
        daemon=True, name="Scheduler"
    )
    scheduler_thread.start()

    # ── MCP server ────────────────────────────────────────────────────────────
    mcp_thread = threading.Thread(target=_run_mcp_server, daemon=True, name="MCPServer")
    mcp_thread.start()

    # ── Shutdown handler ──────────────────────────────────────────────────────
    def _shutdown(signum, frame):
        logger.info("[orchestrator] Shutdown signal received.")
        stop_event.set()
        for w in watchers:
            w.stop()
        watchdog_monitor.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    # ── Main event loop ───────────────────────────────────────────────────────
    consume_events(stop_event)


if __name__ == "__main__":
    main()
