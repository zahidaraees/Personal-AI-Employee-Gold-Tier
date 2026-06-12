"""
skills/social_media.py — Gold Tier multi-platform social media drafting.

Covers: Facebook, Instagram, Twitter (X).
All posts are drafted to Vault/SocialMedia/<Platform>Drafts/ and require
explicit approval before publishing (routed through approval_manager).

Permission boundary:
  - Drafting  → auto-approved (no human needed).
  - Publishing → always requires approval (SENSITIVE_ACTION_TYPES).

Weekly Summary:
  - post_weekly_social_summary() aggregates Done tasks and generates
    platform-specific posts for all four channels.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

import openai

from config import OPENAI_API_KEY, OPENAI_MODEL, VAULT_DIR
from utils.logger import logger
from utils.retry_handler import with_retry

__all__ = [
    "draft_facebook_post",
    "draft_instagram_post",
    "draft_twitter_post",
    "post_weekly_social_summary",
]

openai.api_key = OPENAI_API_KEY

# ── Vault dirs ────────────────────────────────────────────────────────────────
_FB_DIR = VAULT_DIR / "SocialMedia" / "FacebookDrafts"
_IG_DIR = VAULT_DIR / "SocialMedia" / "InstagramDrafts"
_TW_DIR = VAULT_DIR / "SocialMedia" / "TwitterDrafts"

# ── Per-platform prompts ──────────────────────────────────────────────────────
_PLATFORM_PROMPTS = {
    "facebook": (
        "You are a social media manager writing for Facebook. "
        "Write an engaging post (150-300 words) that is conversational, "
        "includes a hook, value content, and a call-to-action. "
        "Use 2-3 relevant emojis. Return only the post text."
    ),
    "instagram": (
        "You are a social media manager writing for Instagram. "
        "Write a punchy caption (50-150 words) with a strong opening line, "
        "value, and a CTA. Include 5-10 relevant hashtags at the end. "
        "Return only the caption text with hashtags."
    ),
    "twitter": (
        "You are a social media manager writing for Twitter/X. "
        "Write a tweet under 280 characters that is attention-grabbing, "
        "concise, and ends with a CTA or question. "
        "You may include 1-2 hashtags inline. Return only the tweet text."
    ),
}


@with_retry(max_attempts=3, exceptions=(openai.APIError, ConnectionError))
def _draft_for_platform(platform: str, topic: str, key_points: str) -> str:
    """Call the LLM to generate a platform-optimised social post."""
    system_prompt = _PLATFORM_PROMPTS.get(platform, _PLATFORM_PROMPTS["facebook"])
    user_message = f"Topic: {topic}\nKey points: {key_points}"

    client = openai.OpenAI(api_key=OPENAI_API_KEY)
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        temperature=0.75,
    )
    return response.choices[0].message.content or ""


def _save_draft(directory: Path, platform: str, topic: str, content: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"draft_{timestamp}.md"
    path = directory / filename

    md = f"""---
platform: {platform}
topic: "{topic}"
status: draft
created: {timestamp}
---

# {platform.title()} Draft — {topic}

{content}

---
*Drafted by Personal AI Employee. Move to Approved/ to publish.*
"""
    path.write_text(md, encoding="utf-8")
    logger.info(f"[social_media] {platform.title()} draft saved → {filename}")
    return path


def draft_facebook_post(topic: str, key_points: str = "") -> Path:
    """Draft a Facebook post and save to Vault/SocialMedia/FacebookDrafts/."""
    try:
        content = _draft_for_platform("facebook", topic, key_points)
        return _save_draft(_FB_DIR, "facebook", topic, content)
    except Exception as exc:
        logger.error(f"[social_media] Facebook draft failed: {exc}")
        raise


def draft_instagram_post(topic: str, key_points: str = "") -> Path:
    """Draft an Instagram caption and save to Vault/SocialMedia/InstagramDrafts/."""
    try:
        content = _draft_for_platform("instagram", topic, key_points)
        return _save_draft(_IG_DIR, "instagram", topic, content)
    except Exception as exc:
        logger.error(f"[social_media] Instagram draft failed: {exc}")
        raise


def draft_twitter_post(topic: str, key_points: str = "") -> Path:
    """Draft a Tweet and save to Vault/SocialMedia/TwitterDrafts/."""
    try:
        content = _draft_for_platform("twitter", topic, key_points)
        return _save_draft(_TW_DIR, "twitter", topic, content)
    except Exception as exc:
        logger.error(f"[social_media] Twitter draft failed: {exc}")
        raise


def post_weekly_social_summary() -> None:
    """
    Aggregate completed tasks from Vault/Done/ into a weekly summary,
    then draft posts for all four platforms (LinkedIn, Facebook, Instagram, Twitter).

    Called by scheduler every Friday at 17:00.
    """
    done_dir = VAULT_DIR / "Done"
    done_dir.mkdir(parents=True, exist_ok=True)

    # Collect recent Done files (last 7 days worth)
    done_files = sorted(done_dir.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)[:20]
    summaries = []
    for f in done_files:
        try:
            text = f.read_text(encoding="utf-8")
            # Grab first non-empty line as a summary bullet
            first_line = next((l.strip() for l in text.splitlines() if l.strip()), f.stem)
            summaries.append(f"- {first_line}")
        except Exception:
            summaries.append(f"- {f.stem}")

    if not summaries:
        summaries = ["- No completed tasks this week."]

    topic = "Weekly Business Update"
    key_points = "\n".join(summaries[:10])

    logger.info("[social_media] Generating weekly social summary for all platforms...")

    # LinkedIn is handled by existing skill
    try:
        from skills.linkedin_post import draft_linkedin_post
        draft_linkedin_post(topic=topic, key_points=key_points)
    except Exception as exc:
        logger.error(f"[social_media] LinkedIn weekly draft failed: {exc}")

    for fn in [draft_facebook_post, draft_instagram_post, draft_twitter_post]:
        try:
            fn(topic=topic, key_points=key_points)
        except Exception as exc:
            logger.error(f"[social_media] {fn.__name__} weekly draft failed: {exc}")

    logger.info("[social_media] Weekly social summary drafts complete.")
