"""
Retry utilities built on top of tenacity.
Provides ready-made decorators for common retry policies.
"""

from functools import wraps
from typing import Callable, Tuple, Type

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
    RetryError,
)

from utils.logger import logger

# Re-export so callers only need one import
__all__ = ["with_retry", "RetryError"]

DEFAULT_EXCEPTIONS: Tuple[Type[Exception], ...] = (IOError, OSError, ConnectionError, TimeoutError)


def with_retry(
    max_attempts: int = 3,
    min_wait: float = 1.0,
    max_wait: float = 30.0,
    exceptions: Tuple[Type[Exception], ...] = DEFAULT_EXCEPTIONS,
) -> Callable:
    """
    Decorator factory for exponential-backoff retries.

    Usage:
        @with_retry(max_attempts=5, exceptions=(httpx.HTTPError,))
        def call_api(): ...
    """
    def decorator(func: Callable) -> Callable:
        @retry(
            stop=stop_after_attempt(max_attempts),
            wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
            retry=retry_if_exception_type(exceptions),
            before_sleep=before_sleep_log(logger, "WARNING"),  # type: ignore[arg-type]
            reraise=True,
        )
        @wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)

        return wrapper

    return decorator
