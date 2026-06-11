"""
Safety guardrails: content filtering and action gating.
All outbound actions (post, send, delete) should pass through these checks
before execution.
"""

from __future__ import annotations

import re
from typing import List

from utils.logger import logger

__all__ = ["is_safe_content", "requires_approval", "SENSITIVE_ACTION_TYPES"]

# Action types that must go through the approval workflow before execution
SENSITIVE_ACTION_TYPES: List[str] = [
    "send_email",
    "send_whatsapp",
    "publish_linkedin",
    "delete_file",
    "bank_transfer",
    "external_api_post",
]

# Patterns that flag content as potentially unsafe / requiring human review
_UNSAFE_PATTERNS: List[re.Pattern] = [
    re.compile(r"\b(password|secret|api[_\s]?key|token)\b", re.IGNORECASE),
    re.compile(r"\b(delete all|drop table|rm -rf)\b", re.IGNORECASE),
    re.compile(r"\b(wire transfer|bank account number|routing number)\b", re.IGNORECASE),
]


def is_safe_content(text: str) -> bool:
    """
    Returns True if the content passes basic safety checks.
    Logs a warning and returns False on any match.
    """
    for pattern in _UNSAFE_PATTERNS:
        if pattern.search(text):
            logger.warning(f"[safety] Unsafe pattern detected: '{pattern.pattern}' in content.")
            return False
    return True


def requires_approval(action_type: str) -> bool:
    """
    Returns True if the given action type must be approved by a human
    before execution.
    """
    result = action_type in SENSITIVE_ACTION_TYPES
    if result:
        logger.info(f"[safety] Action '{action_type}' requires human approval.")
    return result
