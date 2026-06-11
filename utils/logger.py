"""
Centralised logging setup using loguru.
All modules should import `logger` from here.
"""

import sys
from pathlib import Path
from loguru import logger

from config import LOG_LEVEL, LOG_DIR


def setup_logger() -> None:
    """Configure sinks: stderr (human-readable) + rotating file (JSON)."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # Remove default handler
    logger.remove()

    # Pretty console output
    logger.add(
        sys.stderr,
        level=LOG_LEVEL,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        colorize=True,
    )

    # Structured JSON log file, rotated daily, kept 30 days
    logger.add(
        LOG_DIR / "agent_{time:YYYY-MM-DD}.log",
        level=LOG_LEVEL,
        rotation="00:00",
        retention="30 days",
        serialize=True,
        enqueue=True,  # thread-safe
    )


setup_logger()

__all__ = ["logger"]
