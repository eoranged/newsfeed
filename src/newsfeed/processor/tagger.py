from __future__ import annotations

import json
import logging

from newsfeed.llm.base import LLMProvider
from newsfeed.models import NewsItem

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a news article analyzer. Given a news article title and optional content,
provide a brief summary (2-3 sentences) and assign relevant tags.

Respond in JSON format only:
{"summary": "...", "tags": ["tag1", "tag2", ...]}

Use lowercase tags from common categories like: technology, programming, ai, security,
science, business, startup, open-source, web, mobile, devops, data, politics, health,
gaming, finance, cloud, linux, python, javascript, rust, go, etc.
Assign 2-5 relevant tags per article."""


async def summarize_and_tag(
    llm: LLMProvider, item: NewsItem
) -> tuple[str, list[str]]:
    """Use LLM to generate a summary and tags for a news item.

    Returns (summary, tags) tuple. Falls back gracefully on errors.
    """
    content_preview = ""
    if item.content:
        content_preview = item.content[:3000]

    prompt = f"Title: {item.title}\n"
    if item.url:
        prompt += f"URL: {item.url}\n"
    if item.author:
        prompt += f"Author: {item.author}\n"
    if content_preview:
        prompt += f"\nContent:\n{content_preview}\n"

    try:
        response = await llm.complete(prompt, system=SYSTEM_PROMPT, max_tokens=512)
        return _parse_response(response, item.title)
    except Exception:
        logger.warning("LLM summarization failed for item %s", item.id, exc_info=True)
        return _fallback_summary(item)


def _parse_response(response: str, title: str) -> tuple[str, list[str]]:
    """Parse JSON response from LLM."""
    # Try to extract JSON from the response
    text = response.strip()
    # Handle markdown code blocks
    if "```" in text:
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            text = text[start:end]

    try:
        data = json.loads(text)
        summary = data.get("summary", title)
        tags = data.get("tags", [])
        # Validate tags
        tags = [t.lower().strip() for t in tags if isinstance(t, str) and t.strip()][:5]
        return summary, tags
    except (json.JSONDecodeError, AttributeError):
        logger.debug("Failed to parse LLM response as JSON: %s", text[:200])
        return text[:500] if text else title, []


def _fallback_summary(item: NewsItem) -> tuple[str, list[str]]:
    """Generate a basic fallback when LLM is unavailable."""
    summary = item.title
    if item.content:
        # Use first ~200 chars of content as summary
        clean = item.content[:200].strip()
        if clean:
            summary = clean + "..."

    # Basic keyword-based tagging
    import re

    tags: list[str] = []
    title_lower = item.title.lower()
    keyword_tags = {
        "ai": ["artificial intelligence", "machine learning", "llm", "gpt", "neural", " ai ", " ai$"],
        "programming": ["programming", "developer", "code", "software", "engineer"],
        "python": ["python"],
        "javascript": ["javascript", "typescript", "react", "vue", "node"],
        "rust": ["rust", "cargo"],
        "security": ["security", "vulnerability", "hack", "breach", "cve"],
        "linux": ["linux", "kernel", "ubuntu", "debian"],
        "startup": ["startup", "funding", "vc", "series a", "series b"],
        "open-source": ["open source", "open-source", "github", "oss"],
        "cloud": ["aws", "azure", "gcp", "cloud", "kubernetes", "docker"],
    }
    for tag, keywords in keyword_tags.items():
        if any(re.search(r"\b" + re.escape(kw.strip()) + r"\b", title_lower) for kw in keywords):
            tags.append(tag)

    return summary, tags[:5]
