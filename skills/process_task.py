"""
Task processor – takes a raw WatcherEvent and uses the LLM to decide
what action(s) to take, then routes them appropriately.
"""

from __future__ import annotations

from typing import Any, Dict

import openai

from config import OPENAI_API_KEY, OPENAI_MODEL
from utils.logger import logger
from utils.safety import is_safe_content, requires_approval
from watchers.base_watcher import WatcherEvent

__all__ = ["process_task"]

openai.api_key = OPENAI_API_KEY

_SYSTEM_PROMPT = """
You are a Personal AI Employee. Given a raw event (email, message, file), you must:
1. Summarise the event in one sentence.
2. Decide the best action: reply, create_plan, update_dashboard, draft_linkedin_post,
   request_approval, or log_only.
3. Return a JSON object with keys: "summary", "action", "details".
Only output valid JSON, nothing else.
"""


def process_task(event: WatcherEvent) -> Dict[str, Any]:
    """
    Pass a WatcherEvent through the LLM to determine the appropriate action.

    Returns a dict with keys: summary, action, details
    """
    payload_text = str(event.payload)

    if not is_safe_content(payload_text):
        logger.warning(f"[process_task] Unsafe content detected in event {event}. Skipping.")
        return {"summary": "Unsafe content detected.", "action": "log_only", "details": {}}

    logger.info(f"[process_task] Processing event: {event}")

    try:
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Source: {event.source}\nType: {event.event_type}\nPayload: {payload_text}",
                },
            ],
            temperature=0.2,
        )
        import json
        result: Dict[str, Any] = json.loads(response.choices[0].message.content or "{}")
    except Exception as exc:
        logger.error(f"[process_task] LLM call failed: {exc}")
        result = {"summary": str(exc), "action": "log_only", "details": {}}

    action = result.get("action", "log_only")
    if requires_approval(action):
        result["action"] = "request_approval"
        result["original_action"] = action

    logger.info(f"[process_task] Decision → action={result.get('action')}")
    return result
