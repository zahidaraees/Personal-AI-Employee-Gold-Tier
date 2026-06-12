"""
Safety guardrails: content filtering, action gating, and permission boundaries.

Gold Tier additions:
- Permission boundaries for payment amounts:
    < $50  recurring → auto-approved
    $50–$100         → log + flag for review
    > $100           → always requires approval
- Expanded unsafe pattern list.
- `check_payment_boundary()` helper for the Xero integration.
"""

from __future__ import annotations

import re
from typing import List, Tuple

from utils.logger import logger

__all__ = [
    "is_safe_content",
    "requires_approval",
    "check_payment_boundary",
    "SENSITIVE_ACTION_TYPES",
    "PaymentDecision",
]

# ── Permission boundaries ─────────────────────────────────────────────────────
AUTO_APPROVE_THRESHOLD: float = 50.0    # recurring payments below this → auto-approve
REQUIRE_APPROVAL_THRESHOLD: float = 100.0  # any payment above this → always approve


class PaymentDecision:
    AUTO_APPROVED = "auto_approved"
    REVIEW = "review"
    REQUIRES_APPROVAL = "requires_approval"


# Action types that must go through the approval workflow before execution
SENSITIVE_ACTION_TYPES: List[str] = [
    "send_email",
    "send_whatsapp",
    "publish_linkedin",
    "publish_facebook",
    "publish_instagram",
    "publish_twitter",
    "delete_file",
    "bank_transfer",
    "external_api_post",
    "send_xero_invoice",
]

# Patterns that flag content as potentially unsafe / requiring human review
_UNSAFE_PATTERNS: List[re.Pattern] = [
    re.compile(r"\b(password|secret|api[_\s]?key|token)\b", re.IGNORECASE),
    re.compile(r"\b(delete all|drop table|rm -rf)\b", re.IGNORECASE),
    re.compile(r"\b(wire transfer|bank account number|routing number)\b", re.IGNORECASE),
    re.compile(r"\b(private key|ssh key|bearer token)\b", re.IGNORECASE),
    re.compile(r"\b(sudo|chmod 777|eval\(|exec\()\b", re.IGNORECASE),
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


def check_payment_boundary(
    amount: float,
    is_recurring: bool = False,
    description: str = "",
) -> Tuple[str, str]:
    """
    Apply Gold Tier payment permission boundaries.

    Returns
    -------
    (PaymentDecision, reason) tuple.

    Rules
    -----
    - Recurring AND amount < $50  → AUTO_APPROVED
    - $50 ≤ amount ≤ $100         → REVIEW (flag but don't block)
    - amount > $100                → REQUIRES_APPROVAL
    - Non-recurring any amount     → REQUIRES_APPROVAL
    """
    if is_recurring and amount < AUTO_APPROVE_THRESHOLD:
        reason = (
            f"Recurring payment ${amount:.2f} under ${AUTO_APPROVE_THRESHOLD:.0f} "
            f"threshold — auto-approved. ({description})"
        )
        logger.info(f"[safety] {reason}")
        return PaymentDecision.AUTO_APPROVED, reason

    if amount > REQUIRE_APPROVAL_THRESHOLD:
        reason = (
            f"Payment ${amount:.2f} exceeds ${REQUIRE_APPROVAL_THRESHOLD:.0f} "
            f"threshold — requires approval. ({description})"
        )
        logger.warning(f"[safety] {reason}")
        return PaymentDecision.REQUIRES_APPROVAL, reason

    reason = (
        f"Payment ${amount:.2f} in review range "
        f"(${AUTO_APPROVE_THRESHOLD:.0f}–${REQUIRE_APPROVAL_THRESHOLD:.0f}). ({description})"
    )
    logger.info(f"[safety] {reason}")
    return PaymentDecision.REVIEW, reason
