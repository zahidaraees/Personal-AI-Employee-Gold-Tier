"""
Approval manager – routes tasks that require human sign-off to
Vault/Pending_Approval/ and moves them to Approved/ or Rejected/
once a decision file is detected.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Optional

from config import VAULT_DIR, APPROVAL_TIMEOUT_HOURS
from utils.logger import logger

__all__ = ["request_approval", "check_approval_status", "ApprovalStatus"]

PENDING_DIR = VAULT_DIR / "Pending_Approval"
APPROVED_DIR = VAULT_DIR / "Approved"
REJECTED_DIR = VAULT_DIR / "Rejected"


class ApprovalStatus:
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    TIMED_OUT = "timed_out"


def request_approval(action: str, details: Dict[str, Any], task_id: Optional[str] = None) -> Path:
    """
    Write a Markdown approval-request file to Vault/Pending_Approval/.

    Returns the path of the created request file.
    """
    for d in (PENDING_DIR, APPROVED_DIR, REJECTED_DIR):
        d.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    task_id = task_id or timestamp
    filename = f"approval_{task_id}.md"
    request_file = PENDING_DIR / filename

    content = f"""---
task_id: {task_id}
action: {action}
status: pending
created: {timestamp}
timeout_hours: {APPROVAL_TIMEOUT_HOURS}
---

# Approval Request: {action}

**Created:** {timestamp}  
**Task ID:** {task_id}

## Details

```json
{details}
```

## Decision

To approve, move this file to `Vault/Approved/`.  
To reject, move this file to `Vault/Rejected/`.
"""
    request_file.write_text(content, encoding="utf-8")
    logger.info(f"[approval_manager] Approval request created: {request_file}")
    return request_file


def check_approval_status(task_id: str) -> str:
    """
    Check the current status of an approval request by task_id.

    Returns one of: ApprovalStatus.PENDING, APPROVED, REJECTED, TIMED_OUT
    """
    approved = list(APPROVED_DIR.glob(f"*{task_id}*.md"))
    if approved:
        logger.info(f"[approval_manager] Task {task_id} → APPROVED")
        return ApprovalStatus.APPROVED

    rejected = list(REJECTED_DIR.glob(f"*{task_id}*.md"))
    if rejected:
        logger.info(f"[approval_manager] Task {task_id} → REJECTED")
        return ApprovalStatus.REJECTED

    pending = list(PENDING_DIR.glob(f"*{task_id}*.md"))
    if pending:
        created_time = datetime.fromtimestamp(pending[0].stat().st_ctime)
        if datetime.now() - created_time > timedelta(hours=APPROVAL_TIMEOUT_HOURS):
            logger.warning(f"[approval_manager] Task {task_id} → TIMED_OUT")
            return ApprovalStatus.TIMED_OUT
        return ApprovalStatus.PENDING

    logger.warning(f"[approval_manager] Task {task_id} not found in any folder.")
    return ApprovalStatus.PENDING
