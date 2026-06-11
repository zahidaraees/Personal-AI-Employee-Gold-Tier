"""
Plan generator – uses the LLM to create a structured Markdown plan file
and saves it to Vault/Plans/.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

import openai

from config import OPENAI_API_KEY, OPENAI_MODEL, VAULT_DIR
from utils.logger import logger

__all__ = ["generate_plan"]

openai.api_key = OPENAI_API_KEY

PLANS_DIR = VAULT_DIR / "Plans"

_SYSTEM_PROMPT = """
You are a planning assistant. Given a task description, generate a detailed
action plan in Markdown with: title, objective, steps (numbered list), timeline,
and success criteria. Return only the Markdown content.
"""


def generate_plan(task_description: str, context: Dict[str, Any] | None = None) -> Path:
    """
    Generate a plan for the given task and write it to Vault/Plans/.

    Returns the path to the created plan file.
    """
    PLANS_DIR.mkdir(parents=True, exist_ok=True)
    logger.info(f"[plan_generator] Generating plan for: {task_description[:80]}...")

    context_text = f"\nAdditional context: {json.dumps(context)}" if context else ""
    user_message = f"Task: {task_description}{context_text}"

    try:
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.4,
        )
        plan_content = response.choices[0].message.content or "# Plan\n\nNo content generated."
    except Exception as exc:
        logger.error(f"[plan_generator] LLM call failed: {exc}")
        plan_content = f"# Plan Generation Failed\n\nError: {exc}"

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    plan_file = PLANS_DIR / f"plan_{timestamp}.md"
    plan_file.write_text(plan_content, encoding="utf-8")

    logger.info(f"[plan_generator] Plan saved to {plan_file}")
    return plan_file
