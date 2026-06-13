"""
integrations/facebook_client.py -- Facebook Pages Graph API client.

Handles:
- Publishing posts to a Facebook Page
- Fetching engagement metrics (likes, comments, shares, reach)
- Generating daily/weekly summaries saved to Vault/Social_Media/Facebook/

Credentials come exclusively from .env (never the Vault):
  FACEBOOK_PAGE_ACCESS_TOKEN
  FACEBOOK_PAGE_ID

Graph API version: v19.0
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, date
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from config import (
    FACEBOOK_PAGE_ACCESS_TOKEN,
    FACEBOOK_PAGE_ID,
    VAULT_DIR,
)
from utils.logger import logger
from utils.retry_handler import with_retry

__all__ = [
    "publish_facebook_post",
    "get_facebook_metrics",
    "generate_facebook_summary",
]

_GRAPH_BASE = "https://graph.facebook.com/v19.0"
_SUMMARY_DIR = VAULT_DIR / "Social_Media" / "Facebook"


def _is_configured() -> bool:
    return bool(FACEBOOK_PAGE_ACCESS_TOKEN and FACEBOOK_PAGE_ID)


def _headers() -> Dict[str, str]:
    return {"Content-Type": "application/json"}


def _params(extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p: Dict[str, Any] = {"access_token": FACEBOOK_PAGE_ACCESS_TOKEN}
    if extra:
        p.update(extra)
    return p


# ---------------------------------------------------------------------------
# Publishing
# ---------------------------------------------------------------------------

@with_retry(max_attempts=3, exceptions=(httpx.HTTPError, ConnectionError))
def publish_facebook_post(message: str) -> Dict[str, Any]:
    """
    Publish *message* to the configured Facebook Page.

    Returns the Graph API response dict (contains 'id' of the new post).
    Raises RuntimeError when credentials are not configured.
    """
    if not _is_configured():
        raise RuntimeError(
            "Facebook credentials not configured. "
            "Set FACEBOOK_PAGE_ACCESS_TOKEN and FACEBOOK_PAGE_ID in .env"
        )

    url = f"{_GRAPH_BASE}/{FACEBOOK_PAGE_ID}/feed"
    payload = {"message": message}

    with httpx.Client(timeout=20) as client:
        resp = client.post(url, params=_params(), json=payload)
        resp.raise_for_status()

    result = resp.json()
    post_id = result.get("id", "unknown")
    logger.info(f"[facebook] Post published -- id={post_id}")
    return result


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

@with_retry(max_attempts=3, exceptions=(httpx.HTTPError, ConnectionError))
def get_facebook_metrics(days: int = 7) -> Dict[str, Any]:
    """
    Fetch page-level insights for the last *days* days.

    Returns a dict with keys: likes, comments, shares, reach, impressions,
    post_count, period_days, as_of.
    Returns safe defaults when not configured.
    """
    if not _is_configured():
        logger.warning("[facebook] Credentials not set -- returning empty metrics.")
        return _empty_metrics(days)

    since = int((datetime.utcnow() - timedelta(days=days)).timestamp())
    until = int(datetime.utcnow().timestamp())

    metrics_wanted = [
        "page_post_engagements",
        "page_impressions",
        "page_fan_adds",
        "page_views_total",
    ]

    url = f"{_GRAPH_BASE}/{FACEBOOK_PAGE_ID}/insights"
    params = _params({
        "metric": ",".join(metrics_wanted),
        "period": "day",
        "since": since,
        "until": until,
    })

    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
        data = resp.json().get("data", [])
    except Exception as exc:
        logger.error(f"[facebook] Metrics fetch failed: {exc}")
        return _empty_metrics(days)

    # Aggregate totals from daily values
    totals: Dict[str, int] = {m: 0 for m in metrics_wanted}
    for metric_obj in data:
        name = metric_obj.get("name", "")
        if name in totals:
            for point in metric_obj.get("values", []):
                totals[name] += int(point.get("value", 0) or 0)

    # Fetch recent posts count
    posts_url = f"{_GRAPH_BASE}/{FACEBOOK_PAGE_ID}/posts"
    posts_params = _params({"since": since, "until": until, "limit": 100,
                             "fields": "id,created_time"})
    post_count = 0
    try:
        with httpx.Client(timeout=20) as client:
            pr = client.get(posts_url, params=posts_params)
            pr.raise_for_status()
        post_count = len(pr.json().get("data", []))
    except Exception as exc:
        logger.warning(f"[facebook] Post count fetch failed: {exc}")

    return {
        "likes": totals.get("page_fan_adds", 0),
        "impressions": totals.get("page_impressions", 0),
        "engagements": totals.get("page_post_engagements", 0),
        "page_views": totals.get("page_views_total", 0),
        "post_count": post_count,
        "period_days": days,
        "as_of": date.today().isoformat(),
    }


def _empty_metrics(days: int) -> Dict[str, Any]:
    return {
        "likes": 0, "impressions": 0, "engagements": 0,
        "page_views": 0, "post_count": 0,
        "period_days": days, "as_of": date.today().isoformat(),
        "note": "Facebook not configured",
    }


# ---------------------------------------------------------------------------
# Summary generation
# ---------------------------------------------------------------------------

def generate_facebook_summary(period: str = "weekly") -> Path:
    """
    Generate a Markdown performance summary and save to
    Vault/Social_Media/Facebook/YYYY-MM-DD_{period}.md

    period: "daily" | "weekly"
    """
    _SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    days = 1 if period == "daily" else 7
    metrics = get_facebook_metrics(days=days)

    engagement_rate = (
        round(metrics["engagements"] / metrics["impressions"] * 100, 2)
        if metrics["impressions"] > 0 else 0.0
    )

    today = date.today().isoformat()
    title = f"Facebook {period.title()} Summary -- {today}"

    lines = [
        f"# {title}",
        "",
        f"**Period:** Last {days} day(s)  ",
        f"**As of:** {today}",
        "",
        "## Performance Metrics",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Posts Published | {metrics['post_count']} |",
        f"| Page Impressions | {metrics['impressions']:,} |",
        f"| Engagements | {metrics['engagements']:,} |",
        f"| New Page Likes | {metrics['likes']:,} |",
        f"| Page Views | {metrics['page_views']:,} |",
        f"| Engagement Rate | {engagement_rate}% |",
        "",
        "## Engagement Trends",
        "",
    ]

    if metrics["engagements"] > 50:
        lines.append("- Engagement is healthy. Keep posting at current cadence.")
    else:
        lines.append("- Low engagement. Consider posting more frequently or testing new content formats.")

    if metrics["impressions"] > 500:
        lines.append("- Reach is strong. Boost top-performing posts for wider distribution.")
    else:
        lines.append("- Reach is limited. Try posting during peak hours (9am-12pm or 6pm-9pm).")

    lines += [
        "",
        "## Suggested Improvements",
        "",
        "- Use video content -- Facebook prioritises video in the feed algorithm.",
        "- Respond to all comments within 2 hours to boost organic reach.",
        "- Run a poll or question post to increase engagement rate.",
        "- Cross-promote top Instagram posts to Facebook for broader reach.",
        "",
        "---",
        "*Auto-generated by Personal AI Employee. Do not edit manually.*",
    ]

    content = "\n".join(lines)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_file = _SUMMARY_DIR / f"{today}_{period}_{ts}.md"
    out_file.write_text(content, encoding="utf-8")
    logger.info(f"[facebook] {period.title()} summary saved -- {out_file.name}")
    return out_file
