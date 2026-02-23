from __future__ import annotations

import logging

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

MAX_CONTENT_LENGTH = 10_000


async def enrich_item(url: str) -> str | None:
    """Fetch and extract main text content from a URL."""
    if not url or url.startswith("https://news.ycombinator.com"):
        return None

    try:
        async with httpx.AsyncClient(
            timeout=15.0, follow_redirects=True, headers={"User-Agent": "newsfeed-bot/0.1"}
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "")
            if "text/html" not in content_type:
                return None
            return _extract_text(resp.text)
    except Exception:
        logger.debug("Failed to enrich URL %s", url, exc_info=True)
        return None


def _extract_text(html: str) -> str | None:
    """Extract readable text from HTML content."""
    soup = BeautifulSoup(html, "html.parser")

    # Remove script, style, nav, footer elements
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form"]):
        tag.decompose()

    # Try to find article content
    article = soup.find("article")
    if article:
        text = article.get_text(separator="\n", strip=True)
    else:
        # Fall back to body
        body = soup.find("body")
        text = body.get_text(separator="\n", strip=True) if body else ""

    if not text:
        return None

    # Clean up: collapse whitespace, limit length
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    text = "\n".join(lines)
    if len(text) > MAX_CONTENT_LENGTH:
        text = text[:MAX_CONTENT_LENGTH] + "..."
    return text if len(text) > 100 else None
