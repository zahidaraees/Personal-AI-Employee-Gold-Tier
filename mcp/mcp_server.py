"""
MCP (Model Context Protocol) server – exposes skills and Vault data
over a WebSocket so external agents or UIs can invoke them.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict

import websockets
from websockets.server import WebSocketServerProtocol

from config import MCP_HOST, MCP_PORT
from utils.logger import logger
from skills.process_task import process_task
from skills.plan_generator import generate_plan
from skills.dashboard_updater import update_dashboard
from skills.approval_manager import request_approval, check_approval_status
from audit.business_audit import run_business_audit
from audit.subscription_analyzer import analyze_subscriptions

__all__ = ["start_mcp_server"]

# ── Dispatch table ────────────────────────────────────────────────────────────

async def _dispatch(method: str, params: Dict[str, Any]) -> Any:
    """Route an incoming RPC call to the appropriate skill."""
    if method == "update_dashboard":
        update_dashboard(params.get("notes"))
        return {"status": "ok"}

    elif method == "generate_plan":
        path = generate_plan(
            task_description=params["task_description"],
            context=params.get("context"),
        )
        return {"plan_file": str(path)}

    elif method == "run_business_audit":
        path = run_business_audit()
        return {"report_file": str(path)}

    elif method == "analyze_subscriptions":
        path = analyze_subscriptions()
        return {"report_file": str(path)}

    elif method == "request_approval":
        path = request_approval(
            action=params["action"],
            details=params["details"],
            task_id=params.get("task_id"),
        )
        return {"request_file": str(path)}

    elif method == "check_approval":
        status = check_approval_status(params["task_id"])
        return {"status": status}

    else:
        raise ValueError(f"Unknown method: {method!r}")


# ── WebSocket handler ─────────────────────────────────────────────────────────

async def _handle_connection(websocket: WebSocketServerProtocol) -> None:
    client = websocket.remote_address
    logger.info(f"[mcp_server] Client connected: {client}")

    async for raw_message in websocket:
        try:
            message: Dict[str, Any] = json.loads(raw_message)
            method = message.get("method", "")
            params = message.get("params", {})
            req_id = message.get("id")

            logger.info(f"[mcp_server] RPC call: method={method!r} id={req_id}")
            result = await _dispatch(method, params)
            response = {"id": req_id, "result": result, "error": None}

        except Exception as exc:
            logger.error(f"[mcp_server] Error handling message: {exc}")
            response = {"id": message.get("id"), "result": None, "error": str(exc)}

        await websocket.send(json.dumps(response))

    logger.info(f"[mcp_server] Client disconnected: {client}")


# ── Entry point ───────────────────────────────────────────────────────────────

async def start_mcp_server() -> None:
    """Start the WebSocket MCP server."""
    logger.info(f"[mcp_server] Listening on ws://{MCP_HOST}:{MCP_PORT}")
    async with websockets.serve(_handle_connection, MCP_HOST, MCP_PORT):
        await asyncio.Future()  # run forever


if __name__ == "__main__":
    asyncio.run(start_mcp_server())
