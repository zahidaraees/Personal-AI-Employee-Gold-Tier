"""
Central configuration for the Personal AI Employee system — Gold Tier.
Loads settings from environment variables and .env file.
Never store secrets in the Vault — use .env exclusively.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Base paths ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
VAULT_DIR = BASE_DIR / "Vault"

# ── LLM / AI ─────────────────────────────────────────────────────────────────
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o")

# ── Gmail ────────────────────────────────────────────────────────────────────
GMAIL_CREDENTIALS_FILE: str = os.getenv("GMAIL_CREDENTIALS_FILE", "credentials.json")
GMAIL_TOKEN_FILE: str = os.getenv("GMAIL_TOKEN_FILE", "token.json")
GMAIL_POLL_INTERVAL: int = int(os.getenv("GMAIL_POLL_INTERVAL", "60"))  # seconds

# ── WhatsApp ─────────────────────────────────────────────────────────────────
WHATSAPP_API_URL: str = os.getenv("WHATSAPP_API_URL", "")
WHATSAPP_API_TOKEN: str = os.getenv("WHATSAPP_API_TOKEN", "")
WHATSAPP_POLL_INTERVAL: int = int(os.getenv("WHATSAPP_POLL_INTERVAL", "30"))

# ── LinkedIn ─────────────────────────────────────────────────────────────────
LINKEDIN_ACCESS_TOKEN: str = os.getenv("LINKEDIN_ACCESS_TOKEN", "")
LINKEDIN_PERSON_URN: str = os.getenv("LINKEDIN_PERSON_URN", "")

# ── Facebook ─────────────────────────────────────────────────────────────────
FACEBOOK_PAGE_ACCESS_TOKEN: str = os.getenv("FACEBOOK_PAGE_ACCESS_TOKEN", "")
FACEBOOK_PAGE_ID: str = os.getenv("FACEBOOK_PAGE_ID", "")

# ── Instagram ────────────────────────────────────────────────────────────────
INSTAGRAM_ACCESS_TOKEN: str = os.getenv("INSTAGRAM_ACCESS_TOKEN", "")
INSTAGRAM_BUSINESS_ACCOUNT_ID: str = os.getenv("INSTAGRAM_BUSINESS_ACCOUNT_ID", "")

# ── Twitter / X ──────────────────────────────────────────────────────────────
TWITTER_API_KEY: str = os.getenv("TWITTER_API_KEY", "")
TWITTER_API_SECRET: str = os.getenv("TWITTER_API_SECRET", "")
TWITTER_ACCESS_TOKEN: str = os.getenv("TWITTER_ACCESS_TOKEN", "")
TWITTER_ACCESS_TOKEN_SECRET: str = os.getenv("TWITTER_ACCESS_TOKEN_SECRET", "")
TWITTER_BEARER_TOKEN: str = os.getenv("TWITTER_BEARER_TOKEN", "")

# ── Xero ─────────────────────────────────────────────────────────────────────
XERO_CLIENT_ID: str = os.getenv("XERO_CLIENT_ID", "")
XERO_CLIENT_SECRET: str = os.getenv("XERO_CLIENT_SECRET", "")
XERO_TENANT_ID: str = os.getenv("XERO_TENANT_ID", "")
XERO_REFRESH_TOKEN: str = os.getenv("XERO_REFRESH_TOKEN", "")

# ── Approval ─────────────────────────────────────────────────────────────────
APPROVAL_TIMEOUT_HOURS: int = int(os.getenv("APPROVAL_TIMEOUT_HOURS", "24"))

# ── Payment permission boundaries ────────────────────────────────────────────
PAYMENT_AUTO_APPROVE_LIMIT: float = float(os.getenv("PAYMENT_AUTO_APPROVE_LIMIT", "50"))
PAYMENT_REQUIRE_APPROVAL_LIMIT: float = float(os.getenv("PAYMENT_REQUIRE_APPROVAL_LIMIT", "100"))

# ── Watchdog ─────────────────────────────────────────────────────────────────
WATCHDOG_HEALTH_INTERVAL: int = int(os.getenv("WATCHDOG_HEALTH_INTERVAL", "120"))

# ── Logging ──────────────────────────────────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
LOG_DIR: Path = VAULT_DIR / "Logs"

# ── MCP ──────────────────────────────────────────────────────────────────────
MCP_HOST: str = os.getenv("MCP_HOST", "0.0.0.0")
MCP_PORT: int = int(os.getenv("MCP_PORT", "8765"))

# ── Sandbox / dry-run ─────────────────────────────────────────────────────────
DRY_RUN: bool = os.getenv("DRY_RUN", "false").lower() in ("1", "true", "yes")

# ── Social publishing mode ─────────────────────────────────────────────────────
# When True, social posts publish immediately without waiting for Vault approval
SOCIAL_AUTO_APPROVE: bool = os.getenv("SOCIAL_AUTO_APPROVE", "false").lower() in ("1", "true", "yes")
