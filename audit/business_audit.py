"""
Business audit – reads Vault/Bank_Transactions.md and Vault/Business_Goals.md
and produces a structured audit report using the LLM.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openai

from config import OPENAI_API_KEY, OPENAI_MODEL, VAULT_DIR
from utils.logger import logger

__all__ = ["run_business_audit"]

openai.api_key = OPENAI_API_KEY

TRANSACTIONS_FILE = VAULT_DIR / "Bank_Transactions.md"
GOALS_FILE = VAULT_DIR / "Business_Goals.md"
BRIEFINGS_DIR = VAULT_DIR / "Briefings"

_SYSTEM_PROMPT = """
You are a business analyst. Given bank transactions and business goals,
produce a concise audit report in Markdown with:
1. Key financial observations
2. Progress toward goals
3. Risks or anomalies
4. Recommended next actions
Keep it factual and actionable.
"""


def _read_file_safe(path: Path) -> str:
    """Read a file, returning a placeholder if it doesn't exist."""
    if path.exists():
        return path.read_text(encoding="utf-8")
    return f"*File not found: {path.name}*"


def run_business_audit() -> Path:
    """
    Run a full business audit and save the report to Vault/Briefings/.

    Returns the path to the generated report.
    """
    BRIEFINGS_DIR.mkdir(parents=True, exist_ok=True)

    transactions = _read_file_safe(TRANSACTIONS_FILE)
    goals = _read_file_safe(GOALS_FILE)

    user_message = (
        f"## Bank Transactions\n{transactions}\n\n"
        f"## Business Goals\n{goals}"
    )

    logger.info("[business_audit] Running business audit...")

    try:
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.3,
        )
        report = response.choices[0].message.content or "No report generated."
    except Exception as exc:
        logger.error(f"[business_audit] LLM call failed: {exc}")
        report = f"# Audit Failed\n\nError: {exc}"

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_file = BRIEFINGS_DIR / f"audit_{timestamp}.md"
    report_file.write_text(report, encoding="utf-8")

    logger.info(f"[business_audit] Report saved to {report_file}")
    return report_file
