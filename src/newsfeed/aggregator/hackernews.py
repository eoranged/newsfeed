from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from newsfeed.aggregator.base import Aggregator, RawNewsItem, parse_source_config
from newsfeed.models import Source

logger = logging.getLogger(__name__)

HN_API = "https://hacker-news.firebaseio.com/v0"


class HackerNewsAggregator(Aggregator):
    def __init__(self) -> None:
        self._client = httpx.AsyncClient(timeout=30.0)

    async def fetch(self, source: Source) -> list[RawNewsItem]:
        config = parse_source_config(source)
        feed_type = config.get("feed", "top")  # top | new | best | ask | show
        limit = min(config.get("limit", 50), 200)

        endpoint = f"{HN_API}/{feed_type}stories.json"
        resp = await self._client.get(endpoint)
        resp.raise_for_status()
        story_ids: list[int] = resp.json()[:limit]

        items: list[RawNewsItem] = []
        for story_id in story_ids:
            try:
                item = await self._fetch_item(story_id)
                if item:
                    items.append(item)
            except Exception:
                logger.warning("Failed to fetch HN item %s", story_id, exc_info=True)
        return items

    async def _fetch_item(self, item_id: int) -> RawNewsItem | None:
        resp = await self._client.get(f"{HN_API}/item/{item_id}.json")
        resp.raise_for_status()
        data = resp.json()
        if not data or data.get("type") != "story" or data.get("dead") or data.get("deleted"):
            return None

        return RawNewsItem(
            source_type="hackernews",
            external_id=str(item_id),
            title=data.get("title", ""),
            url=data.get("url", f"https://news.ycombinator.com/item?id={item_id}"),
            content=data.get("text"),
            author=data.get("by"),
            score=data.get("score", 0),
            published_at=datetime.fromtimestamp(data.get("time", 0), tz=timezone.utc),
            extra={"comments": data.get("descendants", 0)},
        )

    async def close(self) -> None:
        await self._client.aclose()
