from __future__ import annotations

import logging
from difflib import SequenceMatcher
from urllib.parse import urlparse

from newsfeed.models import NewsItem

logger = logging.getLogger(__name__)

# Threshold for title similarity to consider items duplicates
TITLE_SIMILARITY_THRESHOLD = 0.85


def deduplicate(
    new_items: list[NewsItem], all_items: list[NewsItem]
) -> list[NewsItem]:
    """Find duplicate items among new_items by comparing URLs and title similarity.

    Returns the list of items that should be removed (duplicates with lower score).
    """
    to_remove: list[NewsItem] = []

    # Build URL index from existing processed items
    url_index: dict[str, NewsItem] = {}
    for item in all_items:
        if item.processed:
            normalized = _normalize_url(item.url)
            url_index[normalized] = item

    for item in new_items:
        normalized = _normalize_url(item.url)

        # Check exact URL match
        if normalized in url_index:
            existing = url_index[normalized]
            if existing.id != item.id:
                # Keep the one with higher score
                if item.score <= existing.score:
                    to_remove.append(item)
                    logger.debug("Dedup (URL): removing %s, keeping %s", item.id, existing.id)
                    continue

        # Check title similarity against recent items
        for other in all_items:
            if other.id == item.id or other in to_remove:
                continue
            if other.processed and _titles_similar(item.title, other.title):
                if item.score <= other.score:
                    to_remove.append(item)
                    logger.debug("Dedup (title): removing %s, keeping %s", item.id, other.id)
                    break

    return to_remove


def _normalize_url(url: str) -> str:
    """Normalize a URL for comparison."""
    parsed = urlparse(url)
    # Remove www prefix, trailing slashes, and fragments
    host = parsed.hostname or ""
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.rstrip("/")
    return f"{host}{path}"


def _titles_similar(a: str, b: str) -> bool:
    """Check if two titles are similar enough to be considered duplicates."""
    if not a or not b:
        return False
    a_lower = a.lower().strip()
    b_lower = b.lower().strip()
    if a_lower == b_lower:
        return True
    return SequenceMatcher(None, a_lower, b_lower).ratio() >= TITLE_SIMILARITY_THRESHOLD
