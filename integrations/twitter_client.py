"""
integrations/twitter_client.py -- Twitter / X API v2 client.

Handles:
- Publishing tweets (text, up to 280 chars)
- Fetching tweet metrics (impressions, likes, retweets, replies, clicks)
- Generating weekly performance summaries with AI recommendations
- Saving summaries to Vault/Social_Media/Twitter/

Required env vars:
  TWITTER_BEARER_TOKEN          -- for read-only endpoints
  TWITTER_API_KEY               -- OAuth 1.0a consumer key
  TWITTER_API_SECRET            -- OAuth 1.0a consumer secret
  TWITTER_ACCESS_TOKEN          -- OAuth 1.0a access token
  TWITTER_ACCESS_TOKEN_SECRET   -- OAuth 1.0a access secret

Uses tweepy v4 for OAuth handling.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import openai

from config import (
    TWITTER_API_KEY,
    TWITTER_API_SECRET,
    TWITTER_ACCESS_TOKEN,
    TWITTER_ACCESS_TOKEN_SECRET,
    TWITTER_BEARER_TOKEN,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    VAULT_DIR,
)
from utils.logger import logger
from utils.retry_handler import with_retry

__all__ = [
    "publish_tweet",
    "get_twitter_metrics",
    "generate_twitter_summary",
]

_SUMMARY_DIR = VAULT_DIR / "Social_Media" / "Twitter"

# Try importing tweepy -- graceful fallback if not installed
try:
    import tweepy  # type: ignore
    _TWEEPY_AVAILABLE = True
except ImportError:
    _TWEEPY_AVAILABLE = False
    logger.warning("[twitter] tweepy not installed. Run: pip install tweepy>=4.14.0")


def _is_configured() -> bool:
    return bool(
        _TWEEPY_AVAILABLE
        and TWITTER_API_KEY
        and TWITTER_API_SECRET
        and TWITTER_ACCESS_TOKEN
        and TWITTER_ACCESS_TOKEN_SECRET
    )


def _get_client_v2() -> "tweepy.Client":
    """Return an authenticated tweepy v2 Client."""
    return tweepy.Client(
        bearer_token=TWITTER_BEARER_TOKEN,
        consumer_key=TWITTER_API_KEY,
        consumer_secret=TWITTER_API_SECRET,
        access_token=TWITTER_ACCESS_TOKEN,
        access_token_secret=TWITTER_ACCESS_TOKEN_SECRET,
        wait_on_rate_limit=True,
    )


# ---------------------------------------------------------------------------
# Publishing
# ---------------------------------------------------------------------------

@with_retry(max_attempts=3, exceptions=(ConnectionError, TimeoutError))
def publish_tweet(text: str) -> Dict[str, Any]:
    """
    Publish *text* as a tweet.

    Enforces 280-character limit (truncates with ellipsis if needed).
    Returns tweepy Response data dict.
    Raises RuntimeError when credentials are not configured.
    """
    if not _is_configured():
        raise RuntimeError(
            "Twitter credentials not configured. "
            "Set TWITTER_API_KEY, TWITTER_API_SECRET, "
            "TWITTER_ACCESS_TOKEN, TWITTER_ACCESS_TOKEN_SECRET in .env"
        )

    # Enforce character limit
    if len(text) > 280:
        text = text[:277] + "..."
        logger.warning("[twitter] Tweet truncated to 280 characters.")

    client = _get_client_v2()
    response = client.create_tweet(text=text)

    tweet_id = response.data.get("id", "unknown") if response.data else "unknown"
    logger.info(f"[twitter] Tweet published -- id={tweet_id}")
    return dict(response.data) if response.data else {}


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def get_twitter_metrics(days: int = 7) -> Dict[str, Any]:
    """
    Fetch tweet-level metrics for tweets posted in the last *days* days.

    Returns aggregate totals: impressions, likes, retweets, replies,
    url_clicks, post_count, top_tweet, engagement_rate, as_of.
    Safe defaults when not configured.
    """
    if not _is_configured():
        logger.warning("[twitter] Credentials not set -- returning empty metrics.")
        return _empty_metrics(days)

    try:
        client = _get_client_v2()

        # Get our own user ID
        me = client.get_me(user_fields=["id"])
        if not me or not me.data:
            logger.error("[twitter] Could not fetch authenticated user.")
            return _empty_metrics(days)
        user_id = me.data.id

        # Fetch recent tweets
        start_time = datetime.now(timezone.utc) - timedelta(days=days)
        tweets_resp = client.get_users_tweets(
            id=user_id,
            start_time=start_time,
            max_results=100,
            tweet_fields=["public_metrics", "created_at", "text"],
        )

        tweets: List[Any] = tweets_resp.data or []

        total_impressions = 0
        total_likes = 0
        total_retweets = 0
        total_replies = 0
        total_url_clicks = 0
        top_tweet_text = ""
        top_tweet_impressions = 0

        for tw in tweets:
            pm = tw.public_metrics or {}
            imp = pm.get("impression_count", 0) or 0
            likes = pm.get("like_count", 0) or 0
            rts = pm.get("retweet_count", 0) or 0
            replies = pm.get("reply_count", 0) or 0
            clicks = pm.get("url_link_clicks", 0) or 0

            total_impressions += imp
            total_likes += likes
            total_retweets += rts
            total_replies += replies
            total_url_clicks += clicks

            if imp > top_tweet_impressions:
                top_tweet_impressions = imp
                top_tweet_text = tw.text or ""

        post_count = len(tweets)
        total_engagements = total_likes + total_retweets + total_replies
        engagement_rate = (
            round(total_engagements / total_impressions * 100, 2)
            if total_impressions > 0 else 0.0
        )

        return {
            "post_count": post_count,
            "impressions": total_impressions,
            "likes": total_likes,
            "retweets": total_retweets,
            "replies": total_replies,
            "url_clicks": total_url_clicks,
            "engagement_rate": engagement_rate,
            "top_tweet": top_tweet_text[:280],
            "top_tweet_impressions": top_tweet_impressions,
            "period_days": days,
            "as_of": date.today().isoformat(),
        }

    except Exception as exc:
        logger.error(f"[twitter] Metrics fetch failed: {exc}")
        return _empty_metrics(days)


def _empty_metrics(days: int) -> Dict[str, Any]:
    return {
        "post_count": 0, "impressions": 0, "likes": 0,
        "retweets": 0, "replies": 0, "url_clicks": 0,
        "engagement_rate": 0.0, "top_tweet": "",
        "top_tweet_impressions": 0,
        "period_days": days, "as_of": date.today().isoformat(),
        "note": "Twitter not configured",
    }


# ---------------------------------------------------------------------------
# AI Recommendations
# ---------------------------------------------------------------------------

def _generate_ai_recommendations(metrics: Dict[str, Any]) -> str:
    """Ask GPT to produce 3-5 actionable Twitter recommendations from metrics."""
    try:
        prompt = (
            f"Given these Twitter/X performance metrics for the last "
            f"{metrics['period_days']} days:\n\n"
            f"- Posts: {metrics['post_count']}\n"
            f"- Impressions: {metrics['impressions']:,}\n"
            f"- Likes: {metrics['likes']:,}\n"
            f"- Retweets: {metrics['retweets']:,}\n"
            f"- Replies: {metrics['replies']:,}\n"
            f"- Engagement Rate: {metrics['engagement_rate']}%\n"
            f"- Top Post: \"{metrics['top_tweet'][:150]}\"\n\n"
            "Provide 3-5 specific, actionable recommendations to improve "
            "Twitter/X performance next week. Be concise and direct. "
            "Format as a numbered list."
        )
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=400,
        )
        return resp.choices[0].message.content or ""
    except Exception as exc:
        logger.warning(f"[twitter] AI recommendations failed: {exc}")
        return (
            "1. Post consistently -- aim for 1-3 tweets per day.\n"
            "2. Use threads for in-depth content to boost impressions.\n"
            "3. Engage with replies within 1 hour to increase visibility.\n"
            "4. Tweet during peak hours: 8-10am or 6-9pm local time.\n"
            "5. Include one clear call-to-action per tweet."
        )


# ---------------------------------------------------------------------------
# Summary generation
# ---------------------------------------------------------------------------

def generate_twitter_summary(period: str = "weekly") -> Path:
    """
    Generate a Markdown performance summary with AI recommendations.
    Saved to Vault/Social_Media/Twitter/YYYY-MM-DD_{period}_{ts}.md

    period: "daily" | "weekly"
    """
    _SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    days = 1 if period == "daily" else 7
    m = get_twitter_metrics(days=days)
    ai_recs = _generate_ai_recommendations(m)

    today = date.today().isoformat()
    title = f"Twitter/X {period.title()} Summary -- {today}"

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
        f"| Total Impressions | {m['impressions']:,} |",
        f"| Likes | {m['likes']:,} |",
        f"| Retweets | {m['retweets']:,} |",
        f"| Replies | {m['replies']:,} |",
        f"| URL Clicks | {m['url_clicks']:,} |",
        f"| Engagement Rate | {m['engagement_rate']}% |",
        "",
    ]

    if m["top_tweet"]:
        lines += [
            "## Top Performing Post",
            "",
            f"> {m['top_tweet']}",
            "",
            f"*Impressions: {m['top_tweet_impressions']:,}*",
            "",
        ]

    lines += [
        "## AI Recommendations for Next Week",
        "",
        ai_recs,
        "",
        "---",
        "*Auto-generated by Personal AI Employee. Do not edit manually.*",
    ]

    content = "\n".join(lines)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_file = _SUMMARY_DIR / f"{today}_{period}_{ts}.md"
    out_file.write_text(content, encoding="utf-8")
    logger.info(f"[twitter] {period.title()} summary saved -- {out_file.name}")
    return out_file
