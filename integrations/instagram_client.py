"""
integrations/instagram_client.py -- Instagram Graph API client.

Uses the Instagram Graph API (requires Facebook Business account + Instagram
Business or Creator account connected to a Facebook Page).

Handles:
- Publishing single-image and text (caption-only) posts via container flow
- Fetching media insights (likes, comments, reach, impressions, saved)
- Generating daily/weekly summaries saved to Vault/Social_Media/Instagram/

Required env vars:
  INSTAGRAM_ACCESS_TOKEN          -- Page or system-user access token
  INSTAGRAM_BUSINESS_ACCOUNT_ID   -- Instagram Business Account ID (not username)

Graph API version: v19.0
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, date
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from config import (
    INSTAGRAM_ACCESS_TOKEN,
    INSTAGRAM_BUSINESS_ACCOUNT_ID,
    VAULT_DIR,
)
from utils.logger import logger
from utils.retry_handler import with_retry

__all__ = [
    "publish_instagram_post",
    "get_instagram_metrics",
    "generate_instagram_summary",
]

_GRAPH_BASE = "https://graph.facebook.com/v19.0"
_SUMMARY_DIR = VAULT_DIR / "Social_Media" / "Instagram"


def _is_configured() -> bool:
    return bool(INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_BUSINESS_ACCOUNT_ID)


def _p(extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Build query params dict with access token."""
    params: Dict[str, Any] = {"access_token": INSTAGRAM_ACCESS_TOKEN}
    if extra:
        params.update(extra)
    return params


# ---------------------------------------------------------------------------
# Publishing  (caption-only -- no image URL required)
# ---------------------------------------------------------------------------

@with_retry(max_attempts=3, exceptions=(httpx.HTTPError, ConnectionError))
def publish_instagram_post(caption: str, image_url: Optional[str] = None) -> Dict[str, Any]:
    """
    Publish a post to the configured Instagram Business account.

    Two-step container flow:
      1. Create a media container (with or without image_url)
      2. Publish the container

    image_url: publicly accessible HTTPS URL of the image.
               If None, posts caption only (reels/text require image in IG API).
               For caption-only testing, supply a placeholder image URL.

    Returns the publish API response dict (contains 'id').
    """
    if not _is_configured():
        raise RuntimeError(
            "Instagram credentials not configured. "
            "Set INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_BUSINESS_ACCOUNT_ID in .env"
        )

    ig_id = INSTAGRAM_BUSINESS_ACCOUNT_ID

    # Step 1 -- create media container
    container_params: Dict[str, Any] = {"caption": caption}
    if image_url:
        container_params["image_url"] = image_url
        container_params["media_type"] = "IMAGE"
    else:
        # Text-only via REELS requires video; use placeholder text post workaround
        logger.warning(
            "[instagram] No image_url provided. "
            "Instagram requires an image for feed posts. "
            "Supply INSTAGRAM_PLACEHOLDER_IMAGE_URL for text-only posts."
        )
        import os
        placeholder = os.getenv("INSTAGRAM_PLACEHOLDER_IMAGE_URL", "")
        if not placeholder:
            raise ValueError(
                "Instagram requires image_url. "
                "Set INSTAGRAM_PLACEHOLDER_IMAGE_URL in .env or pass image_url."
            )
        container_params["image_url"] = placeholder
        container_params["media_type"] = "IMAGE"

    container_url = f"{_GRAPH_BASE}/{ig_id}/media"
    with httpx.Client(timeout=20) as client:
        cr = client.post(container_url, params=_p(), json=container_params)
        cr.raise_for_status()

    container_id = cr.json().get("id")
    if not container_id:
        raise RuntimeError(f"Instagram container creation failed: {cr.text}")
    logger.info(f"[instagram] Media container created: {container_id}")

    # Step 2 -- publish container
    publish_url = f"{_GRAPH_BASE}/{ig_id}/media_publish"
    with httpx.Client(timeout=20) as client:
        pr = client.post(publish_url, params=_p({"creation_id": container_id}))
        pr.raise_for_status()

    result = pr.json()
    post_id = result.get("id", "unknown")
    logger.info(f"[instagram] Post published -- id={post_id}")
    return result


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

@with_retry(max_attempts=3, exceptions=(httpx.HTTPError, ConnectionError))
def get_instagram_metrics(days: int = 7) -> Dict[str, Any]:
    """
    Fetch account-level insights for the last *days* days.

    Returns: impressions, reach, profile_views, website_clicks, post_count, as_of.
    Safe defaults when not configured.
    """
    if not _is_configured():
        logger.warning("[instagram] Credentials not set -- returning empty metrics.")
        return _empty_metrics(days)

    ig_id = INSTAGRAM_BUSINESS_ACCOUNT_ID
    since = int((datetime.utcnow() - timedelta(days=days)).timestamp())
    until = int(datetime.utcnow().timestamp())

    metrics_wanted = [
        "impressions",
        "reach",
        "profile_views",
        "website_clicks",
        "follower_count",
    ]

    url = f"{_GRAPH_BASE}/{ig_id}/insights"
    params = _p({
        "metric": ",".join(metrics_wanted),
        "period": "day",
        "since": since,
        "until": until,
    })

    totals: Dict[str, int] = {m: 0 for m in metrics_wanted}
    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
        for obj in resp.json().get("data", []):
            name = obj.get("name", "")
            if name in totals:
                for point in obj.get("values", []):
                    totals[name] += int(point.get("value", 0) or 0)
    except Exception as exc:
        logger.error(f"[instagram] Insights fetch failed: {exc}")

    # Recent post count
    media_url = f"{_GRAPH_BASE}/{ig_id}/media"
    media_params = _p({
        "fields": "id,timestamp,like_count,comments_count",
        "limit": 50,
    })
    posts: List[Dict[str, Any]] = []
    try:
        with httpx.Client(timeout=20) as client:
            mr = client.get(media_url, params=media_params)
            mr.raise_for_status()
        cutoff = datetime.utcnow() - timedelta(days=days)
        for m in mr.json().get("data", []):
            ts_str = m.get("timestamp", "")
            if ts_str:
                ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).replace(tzinfo=None)
                if ts >= cutoff:
                    posts.append(m)
    except Exception as exc:
        logger.warning(f"[instagram] Media fetch failed: {exc}")

    total_likes = sum(int(p.get("like_count", 0) or 0) for p in posts)
    total_comments = sum(int(p.get("comments_count", 0) or 0) for p in posts)

    return {
        "impressions": totals.get("impressions", 0),
        "reach": totals.get("reach", 0),
        "profile_views": totals.get("profile_views", 0),
        "website_clicks": totals.get("website_clicks", 0),
        "likes": total_likes,
        "comments": total_comments,
        "post_count": len(posts),
        "period_days": days,
        "as_of": date.today().isoformat(),
    }


def _empty_metrics(days: int) -> Dict[str, Any]:
    return {
        "impressions": 0, "reach": 0, "profile_views": 0,
        "website_clicks": 0, "likes": 0, "comments": 0,
        "post_count": 0, "period_days": days,
        "as_of": date.today().isoformat(),
        "note": "Instagram not configured",
    }


# ---------------------------------------------------------------------------
# Summary generation
# ---------------------------------------------------------------------------

def generate_instagram_summary(period: str = "weekly") -> Path:
    """
    Generate a Markdown performance summary and save to
    Vault/Social_Media/Instagram/YYYY-MM-DD_{period}_{ts}.md

    period: "daily" | "weekly"
    """
    _SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    days = 1 if period == "daily" else 7
    m = get_instagram_metrics(days=days)

    engagement = m["likes"] + m["comments"]
    eng_rate = (
        round(engagement / m["reach"] * 100, 2) if m["reach"] > 0 else 0.0
    )

    today = date.today().isoformat()
    title = f"Instagram {period.title()} Summary -- {today}"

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
        f"| Posts Published | {m['post_count']} |",
        f"| Impressions | {m['impressions']:,} |",
        f"| Reach | {m['reach']:,} |",
        f"| Likes | {m['likes']:,} |",
        f"| Comments | {m['comments']:,} |",
        f"| Profile Views | {m['profile_views']:,} |",
        f"| Website Clicks | {m['website_clicks']:,} |",
        f"| Engagement Rate | {eng_rate}% |",
        "",
        "## Engagement Trends",
        "",
    ]

    if eng_rate > 3.0:
        lines.append("- Strong engagement rate (above 3% benchmark). Content is resonating well.")
    elif eng_rate > 1.0:
        lines.append("- Moderate engagement. Test carousel posts and Reels for higher reach.")
    else:
        lines.append("- Low engagement. Focus on stronger hooks in first line and use trending hashtags.")

    lines += [
        "",
        "## Suggested Improvements",
        "",
        "- Post Reels -- Instagram prioritises Reels in the Explore feed.",
        "- Use 5-10 targeted hashtags (mix of niche and popular).",
        "- Post at peak times: 6-9am or 6-9pm in your audience timezone.",
        "- Respond to every comment within the first hour to boost algorithmic reach.",
        "- Use the first caption line as a hook -- it appears in the feed without expanding.",
        "",
        "---",
        "*Auto-generated by Personal AI Employee. Do not edit manually.*",
    ]

    content = "\n".join(lines)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_file = _SUMMARY_DIR / f"{today}_{period}_{ts}.md"
    out_file.write_text(content, encoding="utf-8")
    logger.info(f"[instagram] {period.title()} summary saved -- {out_file.name}")
    return out_file
