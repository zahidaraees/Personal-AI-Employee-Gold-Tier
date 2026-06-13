"""
Dashboard updater -- rewrites Vault/Dashboard.md with a current summary
of pending tasks, recent activity, key metrics, and social media stats.

Gold Tier: includes social media section (Facebook, Instagram, Twitter).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import VAULT_DIR
from utils.logger import logger

__all__ = ["update_dashboard"]

DASHBOARD_FILE = VAULT_DIR / "Dashboard.md"
NEEDS_ACTION_DIR = VAULT_DIR / "Needs_Action"
PENDING_DIR = VAULT_DIR / "Pending_Approval"
DONE_DIR = VAULT_DIR / "Done"


def _count_files(directory: Path) -> int:
    if not directory.exists():
        return 0
    return sum(1 for f in directory.iterdir() if f.suffix == ".md")


def _list_files(directory: Path, limit: int = 5) -> List[str]:
    if not directory.exists():
        return []
    files = sorted(directory.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)
    return [f.stem for f in files[:limit]]


def _social_pending_posts() -> List[str]:
    """Return names of POST_*.md files in Pending_Approval/."""
    if not PENDING_DIR.exists():
        return []
    return [f.stem for f in sorted(
        PENDING_DIR.glob("POST_*.md"),
        key=lambda f: f.stat().st_mtime, reverse=True
    )[:10]]


def _recent_social_logs() -> List[str]:
    """
    Scan today's social log file and return last 5 publish entries.
    """
    from datetime import date
    log_file = VAULT_DIR / "Logs" / f"social_{date.today().isoformat()}.jsonl"
    if not log_file.exists():
        return []
    import json
    entries = []
    try:
        lines = log_file.read_text(encoding="utf-8").strip().splitlines()
        for line in reversed(lines[-20:]):
            try:
                e = json.loads(line)
                status = "published" if e.get("success") else "failed"
                entries.append(
                    f"{e.get('platform','?').title()} | "
                    f"{e.get('topic','?')[:40]} | {status}"
                )
                if len(entries) >= 5:
                    break
            except Exception:
                pass
    except Exception:
        pass
    return entries


def _get_social_metrics_summary() -> str:
    """Try to fetch latest metrics from each platform; return a Markdown table."""
    rows = []
    platforms = [
        ("Facebook", "integrations.facebook_client", "get_facebook_metrics"),
        ("Instagram", "integrations.instagram_client", "get_instagram_metrics"),
        ("Twitter", "integrations.twitter_client", "get_twitter_metrics"),
    ]
    for name, module_path, fn_name in platforms:
        try:
            import importlib
            mod = importlib.import_module(module_path)
            fn = getattr(mod, fn_name)
            m = fn(days=7)
            eng = m.get("engagement_rate", m.get("engagements", 0))
            rows.append(
                f"| {name} | {m.get('post_count', 0)} | "
                f"{m.get('impressions', m.get('reach', 0)):,} | {eng}% |"
            )
        except Exception:
            rows.append(f"| {name} | -- | -- | -- |")

    if not rows:
        return "_Social metrics unavailable._"

    header = (
        "| Platform | Posts (7d) | Impressions/Reach | Engagement Rate |\n"
        "|----------|-----------|-------------------|-----------------|"
    )
    return header + "\n" + "\n".join(rows)


def update_dashboard(extra_notes: Optional[List[str]] = None) -> None:
    """Regenerate Dashboard.md with live stats including social media section."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    needs_action = _count_files(NEEDS_ACTION_DIR)
    pending_approval = _count_files(PENDING_DIR)
    done_total = _count_files(DONE_DIR)

    recent_needs_action = _list_files(NEEDS_ACTION_DIR)
    recent_pending = _list_files(PENDING_DIR)
    social_pending = _social_pending_posts()
    recent_publishes = _recent_social_logs()
    social_metrics = _get_social_metrics_summary()

    notes_section = ""
    if extra_notes:
        notes_section = "\n## Notes\n" + "\n".join(f"- {n}" for n in extra_notes) + "\n"

    needs_action_list = (
        "\n".join(f"- [ ] {item}" for item in recent_needs_action)
        or "_Nothing pending._"
    )
    pending_list = (
        "\n".join(f"- [ ] {item}" for item in recent_pending)
        or "_Nothing awaiting approval._"
    )
    social_pending_list = (
        "\n".join(f"- [ ] {item}" for item in social_pending)
        or "_No social posts pending approval._"
    )
    recent_publishes_list = (
        "\n".join(f"- {entry}" for entry in recent_publishes)
        or "_No posts published today._"
    )

    dashboard_content = f"""# AI Employee Dashboard

> Last updated: {now}

---

## Status Overview

| Category          | Count |
|-------------------|-------|
| Needs Action      | {needs_action} |
| Pending Approval  | {pending_approval} |
| Completed (total) | {done_total} |

---

## Needs Action
{needs_action_list}

---

## Pending Approval
{pending_list}

---

## Social Media

### Pending Social Posts (awaiting approval)
{social_pending_list}

### Recent Publishes (today)
{recent_publishes_list}

### Performance (last 7 days)
{social_metrics}

---
{notes_section}
*Dashboard is auto-generated by Personal AI Employee. Do not edit manually.*
"""

    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    DASHBOARD_FILE.write_text(dashboard_content, encoding="utf-8")
    logger.info(f"[dashboard_updater] Dashboard updated at {now}")
