from __future__ import annotations

import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256

import feedparser
import httpx

from newsfeed.aggregator.base import Aggregator, RawNewsItem, parse_source_config
from newsfeed.models import Source

logger = logging.getLogger(__name__)


class RSSAggregator(Aggregator):
    def __init__(self) -> None:
        self._client = httpx.AsyncClient(timeout=30.0, follow_redirects=True)

    async def fetch(self, source: Source) -> list[RawNewsItem]:
        config = parse_source_config(source)
        feed_url = config.get("url", "")
        if not feed_url:
            logger.warning("RSS source %s has no URL configured", source.id)
            return []

        limit = config.get("limit", 50)

        resp = await self._client.get(feed_url)
        resp.raise_for_status()
        feed = feedparser.parse(resp.text)

        items: list[RawNewsItem] = []
        for entry in feed.entries[:limit]:
            try:
                items.append(self._parse_entry(entry, feed_url))
            except Exception:
                logger.warning("Failed to parse RSS entry", exc_info=True)
        return items

    @staticmethod
    def _parse_entry(entry: dict, feed_url: str) -> RawNewsItem:
        link = entry.get("link", "")
        entry_id = entry.get("id") or link or sha256(
            entry.get("title", "").encode()
        ).hexdigest()

        published_at = None
        for date_field in ("published_parsed", "updated_parsed"):
            parsed = entry.get(date_field)
            if parsed:
                try:
                    published_at = datetime(*parsed[:6], tzinfo=timezone.utc)
                except Exception:
                    pass
                break
        if not published_at:
            for date_str_field in ("published", "updated"):
                date_str = entry.get(date_str_field)
                if date_str:
                    try:
                        published_at = parsedate_to_datetime(date_str)
                    except Exception:
                        pass
                    break

        content = ""
        if entry.get("content"):
            content = entry["content"][0].get("value", "")
        elif entry.get("summary"):
            content = entry["summary"]

        return RawNewsItem(
            source_type="rss",
            external_id=f"rss:{sha256(f'{feed_url}:{entry_id}'.encode()).hexdigest()[:32]}",
            title=entry.get("title", "Untitled"),
            url=link,
            content=content or None,
            author=entry.get("author"),
            score=0,
            published_at=published_at,
        )

    async def close(self) -> None:
        await self._client.aclose()
