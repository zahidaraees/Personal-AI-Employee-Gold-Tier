"""
Dashboard updater – rewrites the Vault/Dashboard.md file with a current
summary of pending tasks, recent activity, and key metrics.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

from config import VAULT_DIR
from utils.logger import logger

__all__ = ["update_dashboard"]

DASHBOARD_FILE = VAULT_DIR / "Dashboard.md"
NEEDS_ACTION_DIR = VAULT_DIR / "Needs_Action"
PENDING_DIR = VAULT_DIR / "Pending_Approval"
DONE_DIR = VAULT_DIR / "Done"


def _count_files(directory: Path) -> int:
    """Return the number of Markdown files in a directory."""
    if not directory.exists():
        return 0
    return sum(1 for f in directory.iterdir() if f.suffix == ".md")


def _list_files(directory: Path, limit: int = 5) -> List[str]:
    """Return file names (without extension) from a directory, most recent first."""
    if not directory.exists():
        return []
    files = sorted(directory.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)
    return [f.stem for f in files[:limit]]


def update_dashboard(extra_notes: List[str] | None = None) -> None:
    """
    Regenerate Dashboard.md with live stats from the Vault folders.
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    needs_action = _count_files(NEEDS_ACTION_DIR)
    pending_approval = _count_files(PENDING_DIR)
    done_today = _count_files(DONE_DIR)

    recent_needs_action = _list_files(NEEDS_ACTION_DIR)
    recent_pending = _list_files(PENDING_DIR)

    notes_section = ""
    if extra_notes:
        notes_section = "\n## Notes\n" + "\n".join(f"- {n}" for n in extra_notes) + "\n"

    dashboard_content = f"""# 🤖 AI Employee Dashboard

> Last updated: {now}

---

## 📊 Status Overview

| Category          | Count |
|-------------------|-------|
| Needs Action      | {needs_action} |
| Pending Approval  | {pending_approval} |
| Completed (total) | {done_today} |

---

## ⚡ Needs Action
{chr(10).join(f'- [ ] {item}' for item in recent_needs_action) or '_Nothing pending._'}

---

## ⏳ Pending Approval
{chr(10).join(f'- [ ] {item}' for item in recent_pending) or '_Nothing awaiting approval._'}

---
{notes_section}
*Dashboard is auto-generated. Do not edit manually.*
"""

    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    DASHBOARD_FILE.write_text(dashboard_content, encoding="utf-8")
    logger.info(f"[dashboard_updater] Dashboard updated at {now}")
