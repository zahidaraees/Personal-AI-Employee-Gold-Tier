"""
Subscription analyzer – parses Bank_Transactions.md to identify
recurring charges and surfaces potential unused or duplicate subscriptions.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

from config import VAULT_DIR
from utils.logger import logger

__all__ = ["analyze_subscriptions"]

TRANSACTIONS_FILE = VAULT_DIR / "Bank_Transactions.md"
BRIEFINGS_DIR = VAULT_DIR / "Briefings"

# Simple regex to extract: date, description, amount from Markdown table rows
# Expects format: | YYYY-MM-DD | Description | -£X.XX |
_ROW_PATTERN = re.compile(
    r"\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*(.+?)\s*\|\s*(-?[\d,]+\.\d{2})\s*\|"
)

# Keywords that typically indicate subscriptions
_SUBSCRIPTION_KEYWORDS = [
    "netflix", "spotify", "adobe", "microsoft", "google", "amazon",
    "subscription", "monthly", "annual", "saas", "pro plan", "premium",
]


def _parse_transactions(text: str) -> List[Dict[str, str]]:
    """Extract transaction rows from Markdown table text."""
    rows = []
    for match in _ROW_PATTERN.finditer(text):
        rows.append({
            "date": match.group(1),
            "description": match.group(2).strip(),
            "amount": match.group(3).replace(",", ""),
        })
    return rows


def _detect_recurring(transactions: List[Dict[str, str]]) -> Dict[str, List[Dict]]:
    """Group transactions by normalised description to spot recurring charges."""
    groups: Dict[str, List[Dict]] = defaultdict(list)
    for tx in transactions:
        key = re.sub(r"\d+", "#", tx["description"].lower()).strip()
        groups[key].append(tx)
    # Keep only groups that appear more than once
    return {k: v for k, v in groups.items() if len(v) > 1}


def analyze_subscriptions() -> Path:
    """
    Identify recurring / subscription charges and write a summary report.

    Returns the path to the generated report.
    """
    BRIEFINGS_DIR.mkdir(parents=True, exist_ok=True)

    if not TRANSACTIONS_FILE.exists():
        logger.warning("[subscription_analyzer] Bank_Transactions.md not found.")
        content = "# Subscription Analysis\n\n*No transaction file found.*"
    else:
        raw = TRANSACTIONS_FILE.read_text(encoding="utf-8")
        transactions = _parse_transactions(raw)
        recurring = _detect_recurring(transactions)

        lines = ["# Subscription & Recurring Charges Analysis", ""]
        lines.append(f"**Transactions parsed:** {len(transactions)}")
        lines.append(f"**Recurring groups found:** {len(recurring)}\n")
        lines.append("---\n")

        for desc, entries in sorted(recurring.items()):
            amounts = [float(e["amount"]) for e in entries]
            total = sum(amounts)
            is_subscription = any(kw in desc for kw in _SUBSCRIPTION_KEYWORDS)
            flag = " ⚠️ *possible subscription*" if is_subscription else ""
            lines.append(f"### {desc}{flag}")
            lines.append(f"- Occurrences: {len(entries)}")
            lines.append(f"- Amounts: {[f'{a:.2f}' for a in amounts]}")
            lines.append(f"- Total spent: {total:.2f}\n")

        content = "\n".join(lines)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_file = BRIEFINGS_DIR / f"subscriptions_{timestamp}.md"
    report_file.write_text(content, encoding="utf-8")

    logger.info(f"[subscription_analyzer] Report saved to {report_file}")
    return report_file
