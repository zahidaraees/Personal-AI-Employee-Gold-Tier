"""
MCP (Model Context Protocol) server — Gold Tier.

Exposes all agent skills over WebSocket JSON-RPC so external agents,
Obsidian plugins, or custom UIs can invoke them.

Gold Tier additions:
- run_ceo_briefing
- draft_facebook_post / draft_instagram_post / draft_twitter_post
- sync_xero_accounts / send_xero_invoice
- get_memory_queue_depth (observability)
- list_vault_files (Vault browsing)
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Dict

import websockets
from websockets.server import WebSocketServerProtocol

from config import MCP_HOST, MCP_PORT, VAULT_DIR
from utils.logger import logger

__all__ = ["start_mcp_server"]


# ── Lazy imports to avoid circular deps at module load ────────────────────────

def _skills():
    from skills.plan_generator import generate_plan
    from skills.dashboard_updater import update_dashboard
    from skills.approval_manager import request_approval, check_approval_status
    from skills.social_media import (
        draft_facebook_post, draft_instagram_post, draft_twitter_post
    )
    from skills.linkedin_post import draft_linkedin_post
    return {
        "generate_plan": generate_plan,
        "update_dashboard": update_dashboard,
        "request_approval": request_approval,
        "check_approval_status": check_approval_status,
        "draft_facebook_post": draft_facebook_post,
        "draft_instagram_post": draft_instagram_post,
        "draft_twitter_post": draft_twitter_post,
        "draft_linkedin_post": draft_linkedin_post,
    }


def _audit():
    from audit.business_audit import run_business_audit
    from audit.subscription_analyzer import analyze_subscriptions
    from audit.ceo_briefing import generate_ceo_briefing
    return {
        "run_business_audit": run_business_audit,
        "analyze_subscriptions": analyze_subscriptions,
        "generate_ceo_briefing": generate_ceo_briefing,
    }


def _xero():
    from integrations.xero_client import sync_xero_accounts, send_xero_invoice, get_xero_summary
    return {
        "sync_xero_accounts": sync_xero_accounts,
        "send_xero_invoice": send_xero_invoice,
        "get_xero_summary": get_xero_summary,
    }


def _memory():
    from core.memory import memory
    return memory


# ── Dispatch table ────────────────────────────────────────────────────────────

async def _dispatch(method: str, params: Dict[str, Any]) -> Any:  # noqa: C901
    """Route an incoming JSON-RPC call to the appropriate skill."""
    s = _skills()
    a = _audit()
    x = _xero()

    # ── Dashboard ─────────────────────────────────────────────────────────────
    if method == "update_dashboard":
        s["update_dashboard"](params.get("notes"))
        return {"status": "ok"}

    # ── Plans ─────────────────────────────────────────────────────────────────
    elif method == "generate_plan":
        path = s["generate_plan"](
            task_description=params["task_description"],
            context=params.get("context"),
        )
        return {"plan_file": str(path)}

    # ── Audit ─────────────────────────────────────────────────────────────────
    elif method == "run_business_audit":
        path = a["run_business_audit"]()
        return {"report_file": str(path)}

    elif method == "analyze_subscriptions":
        path = a["analyze_subscriptions"]()
        return {"report_file": str(path)}

    elif method == "run_ceo_briefing":
        path = a["generate_ceo_briefing"]()
        return {"briefing_file": str(path)}

    # ── Approvals ─────────────────────────────────────────────────────────────
    elif method == "request_approval":
        path = s["request_approval"](
            action=params["action"],
            details=params["details"],
            task_id=params.get("task_id"),
        )
        return {"request_file": str(path)}

    elif method == "check_approval":
        status = s["check_approval_status"](params["task_id"])
        return {"status": status}

    # ── Social media drafts ───────────────────────────────────────────────────
    elif method == "draft_linkedin_post":
        path = s["draft_linkedin_post"](
            topic=params["topic"],
            key_points=params.get("key_points", ""),
        )
        return {"draft_file": str(path)}

    elif method == "draft_facebook_post":
        path = s["draft_facebook_post"](
            topic=params["topic"],
            key_points=params.get("key_points", ""),
        )
        return {"draft_file": str(path)}

    elif method == "draft_instagram_post":
        path = s["draft_instagram_post"](
            topic=params["topic"],
            key_points=params.get("key_points", ""),
        )
        return {"draft_file": str(path)}

    elif method == "draft_twitter_post":
        path = s["draft_twitter_post"](
            topic=params["topic"],
            key_points=params.get("key_points", ""),
        )
        return {"draft_file": str(path)}

    # ── Social publishing pipeline ────────────────────────────────────────────
    elif method == "queue_social_post":
        from skills.social_publisher import create_and_queue_post
        results = create_and_queue_post(
            topic=params["topic"],
            post_type=params.get("post_type", "marketing"),
            key_points=params.get("key_points", ""),
            platforms=params.get("platforms", None),
        )
        return {"results": {k: {kk: str(vv) for kk, vv in v.items()} for k, v in results.items()}}

    elif method == "get_social_summary":
        platform = params.get("platform", "twitter")
        period = params.get("period", "weekly")
        if platform == "facebook":
            from integrations.facebook_client import generate_facebook_summary
            path = generate_facebook_summary(period=period)
        elif platform == "instagram":
            from integrations.instagram_client import generate_instagram_summary
            path = generate_instagram_summary(period=period)
        else:
            from integrations.twitter_client import generate_twitter_summary
            path = generate_twitter_summary(period=period)
        return {"summary_file": str(path)}

    # ── Xero ──────────────────────────────────────────────────────────────────
    elif method == "sync_xero_accounts":
        path = x["sync_xero_accounts"]()
        return {"transactions_file": str(path)}

    elif method == "send_xero_invoice":
        result = x["send_xero_invoice"](
            contact_name=params["contact_name"],
            line_items=params["line_items"],
            due_date=params.get("due_date", ""),
        )
        return {"invoice": result}

    elif method == "get_xero_summary":
        return x["get_xero_summary"]()

    # ── Memory / observability ────────────────────────────────────────────────
    elif method == "get_queue_depth":
        return {"queue_depth": _memory().queue_depth()}

    # ── Vault browser ─────────────────────────────────────────────────────────
    elif method == "list_vault_files":
        folder = params.get("folder", "")
        target = VAULT_DIR / folder if folder else VAULT_DIR
        if not target.exists():
            return {"files": [], "error": f"Folder not found: {folder}"}
        files = [
            {
                "name": f.name,
                "path": str(f.relative_to(VAULT_DIR)),
                "size_bytes": f.stat().st_size,
                "modified": f.stat().st_mtime,
            }
            for f in sorted(target.iterdir())
            if f.is_file() and not f.name.startswith(".")
        ]
        return {"files": files}

    else:
        raise ValueError(f"Unknown MCP method: {method!r}")


# ── WebSocket handler ─────────────────────────────────────────────────────────

async def _handle_connection(websocket: WebSocketServerProtocol) -> None:
    client = websocket.remote_address
    logger.info(f"[mcp_server] Client connected: {client}")

    async for raw_message in websocket:
        message: Dict[str, Any] = {}
        try:
            message = json.loads(raw_message)
            method: str = message.get("method", "")
            params: Dict[str, Any] = message.get("params", {})
            req_id = message.get("id")

            logger.info(f"[mcp_server] RPC ← method={method!r} id={req_id}")
            result = await _dispatch(method, params)
            response = {"id": req_id, "result": result, "error": None}
            logger.info(f"[mcp_server] RPC → method={method!r} ok")

        except Exception as exc:
            logger.error(f"[mcp_server] RPC error for method={message.get('method')!r}: {exc}")
            response = {"id": message.get("id"), "result": None, "error": str(exc)}

        await websocket.send(json.dumps(response))

    logger.info(f"[mcp_server] Client disconnected: {client}")


# ── Entry point ───────────────────────────────────────────────────────────────

async def start_mcp_server() -> None:
    """Start the WebSocket MCP server (Gold Tier — 16 methods)."""
    logger.info(f"[mcp_server] Gold Tier MCP server on ws://{MCP_HOST}:{MCP_PORT}")
    async with websockets.serve(_handle_connection, MCP_HOST, MCP_PORT):
        await asyncio.Future()  # run forever


if __name__ == "__main__":
    asyncio.run(start_mcp_server())
