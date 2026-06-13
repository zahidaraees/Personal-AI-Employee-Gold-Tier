"""
skills/social_publisher.py -- Full social media publish pipeline.

This is the ONLY module that calls the real platform APIs (publish_facebook_post,
publish_instagram_post, publish_tweet). All other social_media.py functions
only produce drafts.

Pipeline per platform:
  1. Generate AI draft  (content already saved by skills/social_media.py)
  2. Write approval file to Vault/Pending_Approval/POST_<PLATFORM>_<DATE>.md
  3. If SOCIAL_AUTO_APPROVE=true  → skip waiting, publish immediately
  4. If SOCIAL_AUTO_APPROVE=false → wait for human to move file to Vault/Approved/
  5. On approval → publish to platform API → log result

Post types supported:
  product_update | business_announcement | educational | marketing | ceo_insight

All activity logged to Vault/Logs/ via existing logger.
Dashboard.md updated after each publish.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, date
from pathlib import Path
from typing import Any, Dict, List, Optional

import openai

from config import OPENAI_API_KEY, OPENAI_MODEL, VAULT_DIR
from skills.approval_manager import request_approval, check_approval_status, ApprovalStatus
from utils.logger import logger
from utils.retry_handler import with_retry

__all__ = [
    "create_and_queue_post",
    "process_approved_social_posts",
    "POST_TYPES",
]

# ── Constants ─────────────────────────────────────────────────────────────────
POST_TYPES = [
    "product_update",
    "business_announcement",
    "educational",
    "marketing",
    "ceo_insight",
]

_PLATFORMS = ["facebook", "instagram", "twitter"]

# When True the system publishes immediately without waiting for approval
SOCIAL_AUTO_APPROVE: bool = os.getenv("SOCIAL_AUTO_APPROVE", "false").lower() in ("1", "true", "yes")

# Vault directories
_PENDING_DIR = VAULT_DIR / "Pending_Approval"
_APPROVED_DIR = VAULT_DIR / "Approved"
_DRAFTS = {
    "facebook": VAULT_DIR / "SocialMedia" / "FacebookDrafts",
    "instagram": VAULT_DIR / "SocialMedia" / "InstagramDrafts",
    "twitter": VAULT_DIR / "SocialMedia" / "TwitterDrafts",
    "linkedin": VAULT_DIR / "SocialMedia" / "LinkedInDrafts",
}

# Per-platform LLM system prompts
_SYSTEM_PROMPTS: Dict[str, str] = {
    "facebook": (
        "You are a social media manager writing for Facebook. "
        "Write an engaging post (150-300 words) with a hook, value, and CTA. "
        "Use 2-3 relevant emojis. Return only the post text."
    ),
    "instagram": (
        "You are a social media manager writing for Instagram. "
        "Write a punchy caption (50-150 words) with a strong opening line, "
        "value, and CTA. Include 5-10 relevant hashtags at the end. "
        "Return only the caption text with hashtags."
    ),
    "twitter": (
        "You are a social media manager writing for Twitter/X. "
        "Write a tweet under 270 characters that is attention-grabbing and concise. "
        "Include 1-2 hashtags. Return only the tweet text."
    ),
}


# ---------------------------------------------------------------------------
# AI Content Generation
# ---------------------------------------------------------------------------

def _generate_content(platform: str, topic: str, post_type: str, key_points: str) -> str:
    """
    Generate platform-optimised content using GPT.
    Returns the generated text.
    """
    system = _SYSTEM_PROMPTS.get(platform, _SYSTEM_PROMPTS["facebook"])
    user_msg = (
        f"Post type: {post_type}\n"
        f"Topic: {topic}\n"
        f"Key points: {key_points}"
    )
    try:
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.75,
        )
        return resp.choices[0].message.content or ""
    except Exception as exc:
        logger.error(f"[social_publisher] Content generation failed for {platform}: {exc}")
        return f"[Content generation failed: {exc}]\n\nTopic: {topic}"


def _save_draft(platform: str, topic: str, post_type: str, content: str) -> Path:
    """Save AI-generated content to the platform's Drafts folder."""
    draft_dir = _DRAFTS.get(platform, VAULT_DIR / "SocialMedia" / f"{platform.title()}Drafts")
    draft_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = draft_dir / f"draft_{ts}.md"
    path.write_text(
        f"---\nplatform: {platform}\ntopic: \"{topic}\"\n"
        f"post_type: {post_type}\nstatus: draft\ncreated: {ts}\n---\n\n"
        f"# {platform.title()} Draft -- {topic}\n\n{content}\n\n"
        f"---\n*Drafted by Personal AI Employee.*\n",
        encoding="utf-8",
    )
    logger.info(f"[social_publisher] Draft saved -- {platform} -- {path.name}")
    return path


# ---------------------------------------------------------------------------
# Approval file
# ---------------------------------------------------------------------------

def _write_approval_file(
    platform: str,
    topic: str,
    post_type: str,
    content: str,
    task_id: str,
    draft_path: Path,
) -> Path:
    """
    Write a human-readable approval file to Vault/Pending_Approval/.
    Filename convention: POST_<PLATFORM>_<YYYY_MM_DD>_<task_id>.md
    """
    _PENDING_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today().strftime("%Y_%m_%d")
    filename = f"POST_{platform.upper()}_{today}_{task_id}.md"
    approval_file = _PENDING_DIR / filename

    body = (
        f"---\n"
        f"task_id: {task_id}\n"
        f"action: publish_{platform}\n"
        f"platform: {platform}\n"
        f"post_type: {post_type}\n"
        f"topic: \"{topic}\"\n"
        f"status: pending\n"
        f"created: {datetime.now().isoformat()}\n"
        f"draft_file: {draft_path}\n"
        f"---\n\n"
        f"# Approval Request: Post to {platform.title()}\n\n"
        f"**Topic:** {topic}  \n"
        f"**Post Type:** {post_type}  \n"
        f"**Task ID:** {task_id}\n\n"
        f"## Content to Publish\n\n"
        f"```\n{content}\n```\n\n"
        f"## Decision\n\n"
        f"- To **approve**: move this file to `Vault/Approved/`\n"
        f"- To **reject**: move this file to `Vault/Rejected/`\n\n"
        f"---\n*Personal AI Employee awaiting your decision.*\n"
    )
    approval_file.write_text(body, encoding="utf-8")
    logger.info(f"[social_publisher] Approval file created -- {filename}")
    return approval_file


# ---------------------------------------------------------------------------
# Platform publish dispatch
# ---------------------------------------------------------------------------

def _publish_to_platform(platform: str, content: str) -> Dict[str, Any]:
    """
    Call the correct platform API to publish *content*.
    All imports are lazy to avoid hard failures when credentials are missing.
    """
    if platform == "facebook":
        from integrations.facebook_client import publish_facebook_post
        return publish_facebook_post(content)

    elif platform == "instagram":
        from integrations.instagram_client import publish_instagram_post
        return publish_instagram_post(caption=content)

    elif platform == "twitter":
        from integrations.twitter_client import publish_tweet
        return publish_tweet(content)

    elif platform == "linkedin":
        from skills.linkedin_post import publish_linkedin_post
        return publish_linkedin_post(content)

    else:
        raise ValueError(f"Unknown platform: {platform}")


def _log_publish_result(
    platform: str, topic: str, task_id: str,
    result: Dict[str, Any], success: bool, error: str = ""
) -> None:
    """Append a JSON line to today's activity log."""
    log_dir = VAULT_DIR / "Logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"social_{date.today().isoformat()}.jsonl"
    entry = {
        "ts": datetime.now().isoformat(),
        "platform": platform,
        "topic": topic,
        "task_id": task_id,
        "success": success,
        "result": result,
        "error": error,
    }
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_and_queue_post(
    topic: str,
    post_type: str = "marketing",
    key_points: str = "",
    platforms: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Generate AI content, save drafts, and queue for approval (or auto-publish).

    Parameters
    ----------
    topic      : str  -- What the post is about.
    post_type  : str  -- One of POST_TYPES.
    key_points : str  -- Bullet points or notes for the LLM.
    platforms  : list -- Subset of ["facebook","instagram","twitter","linkedin"].
                        Defaults to all three social platforms.

    Returns a dict mapping platform -> {"draft_file", "approval_file", "status"}.
    """
    if post_type not in POST_TYPES:
        logger.warning(f"[social_publisher] Unknown post_type '{post_type}'. Using 'marketing'.")
        post_type = "marketing"

    if platforms is None:
        platforms = _PLATFORMS

    results: Dict[str, Any] = {}
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    for platform in platforms:
        task_id = f"{platform}_{ts}"
        try:
            # 1. Generate AI content
            content = _generate_content(platform, topic, post_type, key_points)

            # 2. Save draft to Vault
            draft_path = _save_draft(platform, topic, post_type, content)

            # 3a. Auto-approve mode -- publish immediately
            if SOCIAL_AUTO_APPROVE:
                logger.info(f"[social_publisher] Auto-approve ON -- publishing {platform} immediately.")
                try:
                    api_result = _publish_to_platform(platform, content)
                    _log_publish_result(platform, topic, task_id, api_result, success=True)
                    results[platform] = {
                        "draft_file": str(draft_path),
                        "status": "published",
                        "api_result": api_result,
                    }
                except Exception as pub_exc:
                    _log_publish_result(platform, topic, task_id, {}, success=False, error=str(pub_exc))
                    logger.error(f"[social_publisher] Publish failed for {platform}: {pub_exc}")
                    results[platform] = {
                        "draft_file": str(draft_path),
                        "status": "publish_failed",
                        "error": str(pub_exc),
                    }

            # 3b. Approval mode -- write approval file and wait
            else:
                approval_path = _write_approval_file(
                    platform, topic, post_type, content, task_id, draft_path
                )
                _log_publish_result(
                    platform, topic, task_id,
                    {"approval_file": str(approval_path)}, success=True
                )
                results[platform] = {
                    "draft_file": str(draft_path),
                    "approval_file": str(approval_path),
                    "status": "pending_approval",
                    "task_id": task_id,
                }

        except Exception as exc:
            logger.error(f"[social_publisher] Pipeline failed for {platform}: {exc}")
            results[platform] = {"status": "error", "error": str(exc)}

    # Update dashboard after queuing
    try:
        from skills.dashboard_updater import update_dashboard
        update_dashboard(extra_notes=[f"Social posts queued for: {', '.join(platforms)} -- {topic}"])
    except Exception as exc:
        logger.warning(f"[social_publisher] Dashboard update failed: {exc}")

    return results


def process_approved_social_posts() -> List[Dict[str, Any]]:
    """
    Scan Vault/Approved/ for POST_*.md files and publish them.

    Called by the approval loop in core/orchestrator.py every 15 seconds.
    Returns a list of result dicts.
    """
    _APPROVED_DIR.mkdir(parents=True, exist_ok=True)
    done_dir = VAULT_DIR / "Done"
    done_dir.mkdir(parents=True, exist_ok=True)

    processed = []

    for approval_file in list(_APPROVED_DIR.glob("POST_*.md")):
        try:
            text = approval_file.read_text(encoding="utf-8")
            # Parse frontmatter manually (avoid hard dep on python-frontmatter here)
            meta: Dict[str, Any] = {}
            content_lines = []
            in_fm = False
            fm_done = False
            for line in text.splitlines():
                if line.strip() == "---" and not fm_done:
                    if not in_fm:
                        in_fm = True
                    else:
                        fm_done = True
                elif in_fm and not fm_done:
                    if ":" in line:
                        k, _, v = line.partition(":")
                        meta[k.strip()] = v.strip().strip('"')
                elif fm_done:
                    content_lines.append(line)

            platform = meta.get("platform", "")
            topic = meta.get("topic", "unknown")
            task_id = meta.get("task_id", approval_file.stem)

            if not platform:
                logger.warning(f"[social_publisher] No platform in {approval_file.name}, skipping.")
                continue

            # Extract the content block between ``` fences
            full_text = "\n".join(content_lines)
            post_content = ""
            if "```" in full_text:
                parts = full_text.split("```")
                # parts[1] is the fenced block content
                post_content = parts[1].strip() if len(parts) > 1 else ""
            if not post_content:
                post_content = topic  # fallback

            logger.info(f"[social_publisher] Publishing approved post: {approval_file.name}")
            api_result = _publish_to_platform(platform, post_content)
            _log_publish_result(platform, topic, task_id, api_result, success=True)

            # Move to Done/
            dest = done_dir / approval_file.name
            dest.write_text(text, encoding="utf-8")
            approval_file.unlink()

            processed.append({
                "file": approval_file.name,
                "platform": platform,
                "status": "published",
            })
            logger.info(f"[social_publisher] Post published and moved to Done: {approval_file.name}")

        except Exception as exc:
            logger.error(f"[social_publisher] Failed to process {approval_file.name}: {exc}")
            _log_publish_result(
                meta.get("platform", "unknown"),
                meta.get("topic", "unknown"),
                approval_file.stem,
                {}, success=False, error=str(exc),
            )
            processed.append({
                "file": approval_file.name,
                "status": "failed",
                "error": str(exc),
            })

    return processed
