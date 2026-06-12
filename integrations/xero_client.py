"""
integrations/xero_client.py — Xero accounting integration via xero-python SDK.

Provides:
- OAuth2 token refresh (automatic).
- sync_xero_accounts()  — pull recent transactions → Vault/Bank_Transactions.md
- send_xero_invoice()   — create and send a draft invoice.
- get_xero_summary()    — return a dict of P&L-level numbers for the CEO briefing.

Credentials are loaded exclusively from environment variables.
Never stored in the Vault.

Required env vars:
  XERO_CLIENT_ID
  XERO_CLIENT_SECRET
  XERO_TENANT_ID
  XERO_REFRESH_TOKEN   (obtained via initial OAuth2 flow — see README)
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from config import VAULT_DIR
from utils.logger import logger
from utils.retry_handler import with_retry

__all__ = ["sync_xero_accounts", "send_xero_invoice", "get_xero_summary"]

# ── Config ────────────────────────────────────────────────────────────────────
_CLIENT_ID: str = os.getenv("XERO_CLIENT_ID", "")
_CLIENT_SECRET: str = os.getenv("XERO_CLIENT_SECRET", "")
_TENANT_ID: str = os.getenv("XERO_TENANT_ID", "")
_REFRESH_TOKEN: str = os.getenv("XERO_REFRESH_TOKEN", "")

_TOKEN_URL = "https://identity.xero.com/connect/token"
_API_BASE = "https://api.xero.com/api.xro/2.0"
_BANK_TRANSACTIONS_FILE = VAULT_DIR / "Bank_Transactions.md"

# Module-level token cache (refreshed as needed)
_access_token: Optional[str] = None
_token_expiry: Optional[datetime] = None


# ── Token management ──────────────────────────────────────────────────────────

def _is_configured() -> bool:
    return bool(_CLIENT_ID and _CLIENT_SECRET and _TENANT_ID and _REFRESH_TOKEN)


def _refresh_access_token() -> str:
    """Exchange the refresh token for a new access token."""
    global _access_token, _token_expiry

    if not _is_configured():
        raise RuntimeError(
            "Xero credentials not configured. Set XERO_CLIENT_ID, "
            "XERO_CLIENT_SECRET, XERO_TENANT_ID, XERO_REFRESH_TOKEN."
        )

    resp = httpx.post(
        _TOKEN_URL,
        data={
            "grant_type": "refresh_token",
            "refresh_token": _REFRESH_TOKEN,
            "client_id": _CLIENT_ID,
            "client_secret": _CLIENT_SECRET,
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    _access_token = data["access_token"]
    _token_expiry = datetime.now() + timedelta(seconds=data.get("expires_in", 1800) - 60)
    logger.info("[xero] Access token refreshed.")
    return _access_token


def _get_token() -> str:
    global _access_token, _token_expiry
    if _access_token is None or (
        _token_expiry is not None and datetime.now() >= _token_expiry
    ):
        _refresh_access_token()
    return _access_token  # type: ignore[return-value]


def _headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {_get_token()}",
        "Xero-tenant-id": _TENANT_ID,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


# ── API calls ─────────────────────────────────────────────────────────────────

@with_retry(max_attempts=3, exceptions=(httpx.HTTPError, ConnectionError))
def _get_bank_transactions(days: int = 90) -> List[Dict[str, Any]]:
    since = (date.today() - timedelta(days=days)).isoformat()
    resp = httpx.get(
        f"{_API_BASE}/BankTransactions",
        headers=_headers(),
        params={"where": f'Date >= DateTime({since.replace("-", ",")})', "order": "Date DESC"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("BankTransactions", [])


@with_retry(max_attempts=3, exceptions=(httpx.HTTPError, ConnectionError))
def _create_invoice(payload: Dict[str, Any]) -> Dict[str, Any]:
    resp = httpx.post(
        f"{_API_BASE}/Invoices",
        headers=_headers(),
        content=json.dumps({"Invoices": [payload]}),
        timeout=30,
    )
    resp.raise_for_status()
    invoices = resp.json().get("Invoices", [])
    return invoices[0] if invoices else {}


@with_retry(max_attempts=3, exceptions=(httpx.HTTPError, ConnectionError))
def _get_profit_and_loss() -> Dict[str, Any]:
    from_date = (date.today() - timedelta(days=30)).isoformat()
    to_date = date.today().isoformat()
    resp = httpx.get(
        f"{_API_BASE}/Reports/ProfitAndLoss",
        headers=_headers(),
        params={"fromDate": from_date, "toDate": to_date},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# ── Public interface ──────────────────────────────────────────────────────────

def sync_xero_accounts() -> Path:
    """
    Pull the last 90 days of bank transactions from Xero and write them
    to Vault/Bank_Transactions.md (overwrites with fresh data).

    Returns the path of the updated file.
    Safe to call when Xero is not configured — logs a warning and returns
    the existing file path.
    """
    if not _is_configured():
        logger.warning("[xero] Xero credentials not set — skipping sync.")
        return _BANK_TRANSACTIONS_FILE

    logger.info("[xero] Syncing bank transactions from Xero...")
    try:
        transactions = _get_bank_transactions(days=90)
    except Exception as exc:
        logger.error(f"[xero] Failed to fetch transactions: {exc}")
        return _BANK_TRANSACTIONS_FILE

    lines = [
        "# Bank Transactions (Xero — last 90 days)",
        f"\n_Last synced: {datetime.now().strftime('%Y-%m-%d %H:%M')}_\n",
        "| Date | Description | Amount | Type | Status |",
        "|------|-------------|--------|------|--------|",
    ]
    for tx in transactions:
        tx_date = tx.get("DateString", "")[:10]
        desc = tx.get("Reference", "") or tx.get("BankAccount", {}).get("Name", "—")
        total = tx.get("Total", 0.0)
        tx_type = tx.get("Type", "")
        status = tx.get("Status", "")
        lines.append(f"| {tx_date} | {desc} | {total:.2f} | {tx_type} | {status} |")

    _BANK_TRANSACTIONS_FILE.write_text("\n".join(lines), encoding="utf-8")
    logger.info(f"[xero] Synced {len(transactions)} transactions → Bank_Transactions.md")
    return _BANK_TRANSACTIONS_FILE


def send_xero_invoice(
    contact_name: str,
    line_items: List[Dict[str, Any]],
    due_date: str = "",
) -> Dict[str, Any]:
    """
    Create and send a Xero invoice.

    Parameters
    ----------
    contact_name : str
        Name of the Xero contact to invoice.
    line_items   : list of dicts
        Each dict: {"Description": str, "Quantity": float, "UnitAmount": float}
    due_date     : str
        ISO date string (YYYY-MM-DD). Defaults to 30 days from today.
    """
    if not _is_configured():
        logger.warning("[xero] Xero not configured — cannot send invoice.")
        return {}

    if not due_date:
        due_date = (date.today() + timedelta(days=30)).isoformat()

    payload: Dict[str, Any] = {
        "Type": "ACCREC",
        "Contact": {"Name": contact_name},
        "DueDate": f"/Date({int(datetime.fromisoformat(due_date).timestamp() * 1000)}+0000)/",
        "Status": "SUBMITTED",
        "LineItems": [
            {
                "Description": item.get("Description", "Service"),
                "Quantity": item.get("Quantity", 1.0),
                "UnitAmount": item.get("UnitAmount", 0.0),
                "AccountCode": item.get("AccountCode", "200"),
            }
            for item in line_items
        ],
    }

    logger.info(f"[xero] Creating invoice for '{contact_name}'...")
    try:
        result = _create_invoice(payload)
        invoice_id = result.get("InvoiceID", "unknown")
        logger.info(f"[xero] Invoice created: {invoice_id}")
        return result
    except Exception as exc:
        logger.error(f"[xero] Invoice creation failed: {exc}")
        raise


def get_xero_summary() -> Dict[str, Any]:
    """
    Return a high-level financial summary dict for use in CEO briefings.

    Keys: revenue_30d, expenses_30d, net_profit_30d, currency, as_of
    Returns safe defaults if Xero is not configured.
    """
    if not _is_configured():
        return {
            "revenue_30d": 0.0,
            "expenses_30d": 0.0,
            "net_profit_30d": 0.0,
            "currency": "N/A",
            "as_of": date.today().isoformat(),
            "note": "Xero not configured",
        }

    try:
        pnl = _get_profit_and_loss()
        # Parse Xero P&L report structure
        rows = pnl.get("Reports", [{}])[0].get("Rows", [])
        revenue = 0.0
        expenses = 0.0
        for section in rows:
            title = section.get("Title", "").lower()
            cells = section.get("Rows", [])
            for row in cells:
                vals = row.get("Cells", [])
                if len(vals) >= 2:
                    try:
                        amount = float(vals[1].get("Value", 0) or 0)
                        if "income" in title or "revenue" in title:
                            revenue += amount
                        elif "expense" in title or "cost" in title:
                            expenses += amount
                    except (ValueError, TypeError):
                        pass
        return {
            "revenue_30d": round(revenue, 2),
            "expenses_30d": round(expenses, 2),
            "net_profit_30d": round(revenue - expenses, 2),
            "currency": "AUD",
            "as_of": date.today().isoformat(),
        }
    except Exception as exc:
        logger.error(f"[xero] P&L fetch failed: {exc}")
        return {
            "revenue_30d": 0.0, "expenses_30d": 0.0,
            "net_profit_30d": 0.0, "currency": "N/A",
            "as_of": date.today().isoformat(),
            "error": str(exc),
        }
