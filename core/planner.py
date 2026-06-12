"""
core/planner.py — Multi-step task planner.

Takes a high-level goal (from process_task or CEO briefing) and breaks it
into an ordered list of sub-tasks with assigned skills, then persists the
plan to Vault/Plans/ for auditability.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import openai

from config import OPENAI_API_KEY, OPENAI_MODEL, VAULT_DIR
from utils.logger import logger

__all__ = ["create_execution_plan", "ExecutionPlan"]

PLANS_DIR = VAULT_DIR / "Plans"

_SYSTEM_PROMPT = """
You are a strategic AI planner for a small business.
Given a goal and optional context, output a JSON execution plan with this exact schema:

{
  "title": "Short plan title",
  "objective": "One sentence objective",
  "steps": [
    {
      "id": 1,
      "action": "skill_name",
      "description": "What this step does",
      "inputs": {},
      "depends_on": []
    }
  ],
  "timeline": "e.g. 3 days",
  "success_criteria": "How we know it worked",
  "risks": ["risk1", "risk2"]
}

Available skills: create_plan, update_dashboard, draft_linkedin_post,
draft_facebook_post, draft_instagram_post, draft_twitter_post,
run_business_audit, analyze_subscriptions, request_approval,
send_xero_invoice, sync_xero_accounts, log_only.

Return valid JSON only.
"""


class ExecutionPlan:
    """Structured representation of a multi-step execution plan."""

    def __init__(self, data: Dict[str, Any], file_path: Optional[Path] = None) -> None:
        self.title: str = data.get("title", "Untitled Plan")
        self.objective: str = data.get("objective", "")
        self.steps: List[Dict[str, Any]] = data.get("steps", [])
        self.timeline: str = data.get("timeline", "")
        self.success_criteria: str = data.get("success_criteria", "")
        self.risks: List[str] = data.get("risks", [])
        self.file_path: Optional[Path] = file_path
        self._raw = data

    def to_markdown(self) -> str:
        lines = [
            f"# {self.title}",
            f"\n**Objective:** {self.objective}",
            f"**Timeline:** {self.timeline}",
            f"**Success Criteria:** {self.success_criteria}",
            "\n## Steps\n",
        ]
        for step in self.steps:
            dep_str = (
                f" _(depends on step {step['depends_on']})_"
                if step.get("depends_on")
                else ""
            )
            lines.append(
                f"{step['id']}. **{step['action']}**{dep_str}  \n"
                f"   {step['description']}"
            )
        if self.risks:
            lines.append("\n## Risks\n")
            for risk in self.risks:
                lines.append(f"- {risk}")
        return "\n".join(lines)

    def __repr__(self) -> str:
        return f"<ExecutionPlan title={self.title!r} steps={len(self.steps)}>"


def create_execution_plan(
    goal: str,
    context: Optional[Dict[str, Any]] = None,
) -> ExecutionPlan:
    """
    Ask the LLM to produce a structured execution plan for *goal*.

    Persists the plan as both JSON and Markdown to Vault/Plans/.
    Returns an ExecutionPlan object.
    """
    PLANS_DIR.mkdir(parents=True, exist_ok=True)

    context_text = json.dumps(context, indent=2) if context else "None provided."
    user_message = f"Goal: {goal}\n\nContext:\n{context_text}"

    logger.info(f"[planner] Creating execution plan for: {goal!r}")

    try:
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.3,
        )
        raw = response.choices[0].message.content or "{}"
        data: Dict[str, Any] = json.loads(raw)
    except Exception as exc:
        logger.error(f"[planner] LLM call failed: {exc}")
        data = {
            "title": "Emergency Fallback Plan",
            "objective": goal,
            "steps": [{"id": 1, "action": "log_only", "description": str(exc),
                        "inputs": {}, "depends_on": []}],
            "timeline": "N/A",
            "success_criteria": "Resolve LLM error",
            "risks": [str(exc)],
        }

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    plan = ExecutionPlan(data)

    # Persist Markdown
    md_file = PLANS_DIR / f"plan_{timestamp}.md"
    md_file.write_text(plan.to_markdown(), encoding="utf-8")

    # Persist JSON for machine consumption
    json_file = PLANS_DIR / f"plan_{timestamp}.json"
    json_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    plan.file_path = md_file
    logger.info(f"[planner] Plan saved → {md_file.name}")
    return plan
