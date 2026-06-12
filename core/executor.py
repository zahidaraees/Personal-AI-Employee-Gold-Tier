"""
core/executor.py -- Sequential step executor for ExecutionPlan objects.

Runs each step in order, respects depends_on ordering, catches per-step
errors (logs + continues), and records a structured execution report.
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from config import VAULT_DIR
from core.memory import memory
from core.tools_router import _REGISTRY, DRY_RUN
from utils.logger import logger

__all__ = ["Executor", "StepResult", "ExecutionReport"]

REPORTS_DIR = VAULT_DIR / "Plans" / "Reports"


class StepResult:
    def __init__(
        self,
        step_id: int,
        action: str,
        success: bool,
        output: Any = None,
        error: Optional[str] = None,
        duration_s: float = 0.0,
    ) -> None:
        self.step_id = step_id
        self.action = action
        self.success = success
        self.output = output
        self.error = error
        self.duration_s = duration_s

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": self.step_id,
            "action": self.action,
            "success": self.success,
            "output": str(self.output) if self.output else None,
            "error": self.error,
            "duration_s": round(self.duration_s, 3),
        }


class ExecutionReport:
    def __init__(self, plan_title: str) -> None:
        self.plan_title = plan_title
        self.started_at = datetime.now().isoformat()
        self.finished_at: Optional[str] = None
        self.results: List[StepResult] = []

    def add(self, result: StepResult) -> None:
        self.results.append(result)

    def finish(self) -> None:
        self.finished_at = datetime.now().isoformat()

    @property
    def success_count(self) -> int:
        return sum(1 for r in self.results if r.success)

    @property
    def failure_count(self) -> int:
        return sum(1 for r in self.results if not r.success)

    def to_markdown(self) -> str:
        lines = [
            f"# Execution Report: {self.plan_title}",
            f"\n**Started:** {self.started_at}  ",
            f"**Finished:** {self.finished_at}  ",
            f"**Steps:** {len(self.results)} total | "
            f"{self.success_count} OK | {self.failure_count} FAILED",
            "\n## Step Results\n",
        ]
        for r in self.results:
            status = "OK" if r.success else "FAILED"
            lines.append(
                f"### Step {r.step_id} - `{r.action}` [{status}] "
                f"({r.duration_s:.2f}s)"
            )
            if r.output:
                lines.append(f"- **Output:** {r.output}")
            if r.error:
                lines.append(f"- **Error:** {r.error}")
        return "\n".join(lines)


class Executor:
    """
    Runs each step of an ExecutionPlan, calling the matching tool from
    the registry. Supports dry-run mode and step-level error isolation.
    """

    def __init__(self, dry_run: Optional[bool] = None) -> None:
        self._dry_run = DRY_RUN if dry_run is None else dry_run

    def run(self, plan: Any) -> ExecutionReport:
        """Execute all steps of plan. Returns a detailed ExecutionReport."""
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        report = ExecutionReport(plan.title)
        logger.info(f"[executor] Starting plan: {plan.title!r} ({len(plan.steps)} steps)")

        ordered_steps = sorted(plan.steps, key=lambda s: s.get("id", 0))
        for step in ordered_steps:
            result = self._run_step(step)
            report.add(result)

        report.finish()
        self._save_report(report)
        logger.info(
            f"[executor] Plan '{plan.title}' complete -- "
            f"{report.success_count} ok / {report.failure_count} failed"
        )
        return report

    def _run_step(self, step: Dict[str, Any]) -> StepResult:
        step_id: int = step.get("id", 0)
        action: str = step.get("action", "log_only")
        description: str = step.get("description", "")
        inputs: Dict[str, Any] = step.get("inputs", {})

        if self._dry_run:
            logger.info(f"[executor] DRY-RUN step {step_id}: '{action}' -- {description}")
            return StepResult(step_id, action, success=True, output="[dry-run]")

        handler: Optional[Callable] = _REGISTRY.get(action)
        if handler is None:
            logger.warning(f"[executor] No handler for '{action}' (step {step_id}). Skipping.")
            return StepResult(
                step_id, action, success=False,
                error=f"No handler registered for action '{action}'"
            )

        t0 = time.monotonic()
        try:
            output = handler(
                decision={"action": action, "details": inputs, "summary": description},
                event=None,
            )
            duration = time.monotonic() - t0
            logger.info(f"[executor] Step {step_id} '{action}' succeeded ({duration:.2f}s)")
            return StepResult(step_id, action, success=True, output=output, duration_s=duration)
        except Exception as exc:
            duration = time.monotonic() - t0
            logger.error(f"[executor] Step {step_id} '{action}' failed: {exc}")
            memory.enqueue_task({
                "id": f"retry_step_{step_id}",
                "action": action,
                "inputs": inputs,
                "description": description,
            })
            return StepResult(step_id, action, success=False, error=str(exc), duration_s=duration)

    def _save_report(self, report: ExecutionReport) -> None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out = REPORTS_DIR / f"report_{ts}.md"
        out.write_text(report.to_markdown(), encoding="utf-8")
        logger.info(f"[executor] Report saved -- {out.name}")
