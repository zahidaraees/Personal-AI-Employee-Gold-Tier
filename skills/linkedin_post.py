"""
LinkedIn post skill – drafts and (optionally) publishes LinkedIn posts.
Drafts are saved to Vault/SocialMedia/LinkedInDrafts/ for approval first.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict

import httpx
import openai

from config import OPENAI_API_KEY, OPENAI_MODEL, LINKEDIN_ACCESS_TOKEN, LINKEDIN_PERSON_URN, VAULT_DIR
from utils.logger import logger
from utils.safety import requires_approval

__all__ = ["draft_linkedin_post", "publish_linkedin_post"]

openai.api_key = OPENAI_API_KEY

DRAFTS_DIR = VAULT_DIR / "SocialMedia" / "LinkedInDrafts"

_SYSTEM_PROMPT = """
You are a professional LinkedIn ghostwriter. Given a topic and key points,
write an engaging LinkedIn post (max 1300 characters). Use a hook opening,
clear paragraphs, and a call-to-action. No hashtag spam – max 3 relevant hashtags.
Return only the post text.
"""


def draft_linkedin_post(topic: str, key_points: str) -> Path:
    """
    Use the LLM to draft a LinkedIn post and save it to LinkedInDrafts/.

    Returns the path to the draft file.
    """
    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)

    try:
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": f"Topic: {topic}\nKey points: {key_points}"},
            ],
            temperature=0.7,
        )
        post_text = response.choices[0].message.content or ""
    except Exception as exc:
        logger.error(f"[linkedin_post] Draft generation failed: {exc}")
        post_text = f"[Draft failed – manual edit required]\n\nTopic: {topic}"

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    draft_file = DRAFTS_DIR / f"draft_{timestamp}.md"
    draft_file.write_text(
        f"---\ntopic: {topic}\nstatus: draft\ncreated: {timestamp}\n---\n\n{post_text}",
        encoding="utf-8",
    )
    logger.info(f"[linkedin_post] Draft saved to {draft_file}")
    return draft_file


def publish_linkedin_post(post_text: str) -> Dict[str, Any]:
    """
    Publish a post to LinkedIn via the API.
    This action requires human approval – call approval_manager first.
    """
    if requires_approval("publish_linkedin"):
        raise PermissionError(
            "publish_linkedin requires approval. Use approval_manager to get sign-off first."
        )

    if not LINKEDIN_ACCESS_TOKEN or not LINKEDIN_PERSON_URN:
        raise ValueError("LinkedIn credentials are not configured.")

    headers = {
        "Authorization": f"Bearer {LINKEDIN_ACCESS_TOKEN}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
    }
    body = {
        "author": LINKEDIN_PERSON_URN,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": post_text},
                "shareMediaCategory": "NONE",
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }

    with httpx.Client(timeout=15) as client:
        response = client.post(
            "https://api.linkedin.com/v2/ugcPosts",
            headers=headers,
            json=body,
        )
        response.raise_for_status()
        logger.info("[linkedin_post] Post published successfully.")
        return response.json()
