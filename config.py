"""
Central configuration for the Personal AI Employee system.
Loads settings from environment variables and .env file.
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

# ── Approval ─────────────────────────────────────────────────────────────────
APPROVAL_TIMEOUT_HOURS: int = int(os.getenv("APPROVAL_TIMEOUT_HOURS", "24"))

# ── Watchdog ─────────────────────────────────────────────────────────────────
WATCHDOG_HEALTH_INTERVAL: int = int(os.getenv("WATCHDOG_HEALTH_INTERVAL", "120"))

# ── Logging ──────────────────────────────────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
LOG_DIR: Path = BASE_DIR / "Vault" / "Logs"

# ── MCP ──────────────────────────────────────────────────────────────────────
MCP_HOST: str = os.getenv("MCP_HOST", "0.0.0.0")
MCP_PORT: int = int(os.getenv("MCP_PORT", "8765"))
