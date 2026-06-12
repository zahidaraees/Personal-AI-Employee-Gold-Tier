"""
audit/ceo_briefing.py — Sunday-night CEO Briefing generator.

Reads:
  - Vault/Business_Goals.md
  - Vault/Done/*.md  (completed tasks)
  - Vault/Bank_Transactions.md
  - Vault/Needs_Action/*.md  (bottlenecks)
  - Xero P&L summary

Produces a structured Monday Morning CEO Briefing in Vault/Briefings/.

Called automatically every Sunday at 21:00 by the scheduler,
and on-demand via `python -m core.orchestrator --briefing`.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List

import openai

from config import OPENAI_API_KEY, OPENAI_MODEL, VAULT_DIR
from audit.subscription_analyzer import analyze_subscriptions
from utils.logger import logger

__all__ = ["generate_ceo_briefing"]

openai.api_key = OPENAI_API_KEY

BRIEFINGS_DIR = VAULT_DIR / "Briefings"

_SYSTEM_PROMPT = """
You are a Chief of Staff writing a Monday Morning CEO Briefing.
Given the data below, produce a crisp, actionable Markdown report structured as:

# Monday Morning CEO Briefing — {date}

## 1. Financial Snapshot
(Revenue, expenses, net profit for the period. Flag anomalies.)

## 2. Goal Progress
(Rate each goal: On Track / At Risk / Behind. One sentence per goal.)

## 3. Completed This Week
(Bulleted list of wins.)

## 4. Bottlenecks & Needs Action
(What is blocked? Who/what is needed to unblock?)

## 5. Subscription Audit
(Recurring charges: flag unused or unexpected ones.)

## 6. Proactive Suggestions
(3-5 specific, actionable recommendations for the week ahead.)

## 7. Key Metrics at a Glance
(Table: Metric | Value | vs Last Week)

Keep it under 600 words. Be direct — no filler. Prioritise what the CEO
must decide or act on today.
"""


def _read_vault_section(directory: Path, max_files: int = 20) -> str:
    """Collect text from up to max_files .md files in a directory."""
    files = sorted(directory.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)
    chunks: List[str] = []
    for f in files[:max_files]:
        try:
            text = f.read_text(encoding="utf-8").strip()
            if text and not text == ".gitkeep":
                chunks.append(f"### {f.stem}\n{text[:800]}")  # cap per file
        except Exception:
            pass
    return "\n\n".join(chunks) if chunks else "_No entries found._"


def _read_file_safe(path: Path, label: str = "") -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    return f"_File not found: {label or path.name}_"


def generate_ceo_briefing() -> Path:
    """
    Generate the Monday Morning CEO Briefing.

    Returns the path to the saved briefing file.
    """
    BRIEFINGS_DIR.mkdir(parents=True, exist_ok=True)

    logger.info("[ceo_briefing] Gathering data for CEO briefing...")

    # ── Data gathering ────────────────────────────────────────────────────────
    goals = _read_file_safe(VAULT_DIR / "Business_Goals.md", "Business_Goals.md")
    transactions = _read_file_safe(VAULT_DIR / "Bank_Transactions.md", "Bank_Transactions.md")
    handbook = _read_file_safe(VAULT_DIR / "Company_Handbook.md", "Company_Handbook.md")
    completed = _read_vault_section(VAULT_DIR / "Done")
    bottlenecks = _read_vault_section(VAULT_DIR / "Needs_Action")

    # ── Subscription audit ────────────────────────────────────────────────────
    try:
        sub_report_path = analyze_subscriptions()
        subscriptions = sub_report_path.read_text(encoding="utf-8")
    except Exception as exc:
        logger.warning(f"[ceo_briefing] Subscription analysis failed: {exc}")
        subscriptions = "_Subscription analysis unavailable._"

    # ── Xero financial snapshot ───────────────────────────────────────────────
    try:
        from integrations.xero_client import get_xero_summary
        xero_data: Dict[str, Any] = get_xero_summary()
        xero_text = (
            f"Revenue (30d): {xero_data.get('currency', '')} "
            f"{xero_data.get('revenue_30d', 0):,.2f}\n"
            f"Expenses (30d): {xero_data.get('currency', '')} "
            f"{xero_data.get('expenses_30d', 0):,.2f}\n"
            f"Net Profit (30d): {xero_data.get('currency', '')} "
            f"{xero_data.get('net_profit_30d', 0):,.2f}\n"
            f"As of: {xero_data.get('as_of', '')}"
        )
        if "error" in xero_data:
            xero_text += f"\n[WARNING] Xero error: {xero_data['error']}"
    except Exception as exc:
        logger.warning(f"[ceo_briefing] Xero summary failed: {exc}")
        xero_text = "_Xero financial data unavailable._"

    today = date.today().strftime("%A, %d %B %Y")

    user_message = f"""
Date: {today}

## Business Goals
{goals}

## Xero Financial Snapshot
{xero_text}

## Bank Transactions
{transactions[:3000]}

## Completed This Week (Vault/Done)
{completed}

## Bottlenecks (Vault/Needs_Action)
{bottlenecks}

## Subscription Analysis
{subscriptions[:2000]}

## Company Handbook (for context)
{handbook[:1000]}
"""

    logger.info("[ceo_briefing] Calling LLM for CEO briefing...")
    try:
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT.replace("{date}", today)},
                {"role": "user", "content": user_message},
            ],
            temperature=0.2,
        )
        report = response.choices[0].message.content or "# Briefing generation failed."
    except Exception as exc:
        logger.error(f"[ceo_briefing] LLM call failed: {exc}")
        report = f"# CEO Briefing Failed\n\nError: {exc}\n\nPlease run manually."

    # ── Save ──────────────────────────────────────────────────────────────────
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    briefing_file = BRIEFINGS_DIR / f"CEO_Briefing_{timestamp}.md"
    briefing_file.write_text(report, encoding="utf-8")

    logger.info(f"[ceo_briefing] ✅ CEO Briefing saved → {briefing_file.name}")
    return briefing_file
