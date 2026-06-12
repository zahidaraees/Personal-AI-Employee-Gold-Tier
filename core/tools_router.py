"""
core/tools_router.py — Central dispatch table for all agent skills.

Maps action strings → callable skill functions.
Supports dry-run (sandbox) mode via --dry-run CLI flag or DRY_RUN env var.
"""

from __future__ import annotations

import os
from typing import Any, Callable, Dict

from utils.logger import logger

__all__ = ["route_action", "register_tool", "DRY_RUN"]

# ── Dry-run / sandbox mode ────────────────────────────────────────────────────
DRY_RUN: bool = (
    os.getenv("DRY_RUN", "false").lower() in ("1", "true", "yes")
)

# ── Tool registry ─────────────────────────────────────────────────────────────
# Populated at startup by each skill module calling register_tool().
_REGISTRY: Dict[str, Callable[..., Any]] = {}


def register_tool(action: str, fn: Callable[..., Any]) -> None:
    """Register a callable under an action name."""
    _REGISTRY[action] = fn
    logger.debug(f"[tools_router] Registered tool: '{action}'")


def route_action(
    decision: Dict[str, Any],
    event: Any,
    dry_run: bool | None = None,
) -> None:
    """
    Dispatch the action chosen by the planner/process_task.

    Parameters
    ----------
    decision : dict  — keys: action, summary, details, [original_action]
    event    : WatcherEvent (or any object with .source / .payload)
    dry_run  : override module-level DRY_RUN flag for testing
    """
    _dry = DRY_RUN if dry_run is None else dry_run

    action: str = decision.get("action", "log_only")
    details: Dict[str, Any] = decision.get("details", {})
    summary: str = decision.get("summary", "")

    if _dry:
        logger.info(
            f"[tools_router] DRY-RUN — would execute '{action}' "
            f"(summary={summary!r}, details={details})"
        )
        return

    handler = _REGISTRY.get(action)
    if handler is None:
        logger.warning(
            f"[tools_router] No handler registered for action '{action}'. "
            "Falling back to log_only."
        )
        logger.info(f"[tools_router] log_only — {summary}")
        return

    try:
        logger.info(f"[tools_router] Executing action: '{action}'")
        handler(decision=decision, event=event)
    except Exception as exc:
        logger.exception(f"[tools_router] Action '{action}' raised an error: {exc}")
