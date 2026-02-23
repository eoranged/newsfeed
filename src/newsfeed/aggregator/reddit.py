from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from newsfeed.aggregator.base import Aggregator, RawNewsItem, parse_source_config
from newsfeed.config import settings
from newsfeed.models import Source

logger = logging.getLogger(__name__)


class RedditAggregator(Aggregator):
    def __init__(self) -> None:
        headers = {"User-Agent": "newsfeed-aggregator/0.1"}
        self._client = httpx.AsyncClient(timeout=30.0, headers=headers, follow_redirects=True)
        self._access_token: str | None = None

    async def _authenticate(self) -> None:
        """Get OAuth token if Reddit credentials are configured."""
        if not settings.reddit_client_id or not settings.reddit_client_secret:
            return
        resp = await self._client.post(
            "https://www.reddit.com/api/v1/access_token",
            auth=(settings.reddit_client_id, settings.reddit_client_secret),
            data={"grant_type": "client_credentials"},
        )
        resp.raise_for_status()
        self._access_token = resp.json().get("access_token")

    async def fetch(self, source: Source) -> list[RawNewsItem]:
        config = parse_source_config(source)
        subreddit = config.get("subreddit", "programming")
        sort = config.get("sort", "hot")  # hot | new | top | rising
        limit = min(config.get("limit", 50), 100)

        await self._authenticate()

        if self._access_token:
            base = "https://oauth.reddit.com"
            self._client.headers["Authorization"] = f"Bearer {self._access_token}"
        else:
            base = "https://www.reddit.com"

        url = f"{base}/r/{subreddit}/{sort}.json"
        resp = await self._client.get(url, params={"limit": limit, "raw_json": 1})
        resp.raise_for_status()
        data = resp.json()

        items: list[RawNewsItem] = []
        for child in data.get("data", {}).get("children", []):
            post = child.get("data", {})
            if post.get("stickied"):
                continue
            try:
                items.append(self._parse_post(post))
            except Exception:
                logger.warning("Failed to parse Reddit post", exc_info=True)
        return items

    @staticmethod
    def _parse_post(post: dict) -> RawNewsItem:
        external_url = post.get("url", "")
        permalink = f"https://www.reddit.com{post.get('permalink', '')}"
        is_self = post.get("is_self", False)

        content = post.get("selftext") if is_self else None

        return RawNewsItem(
            source_type="reddit",
            external_id=f"reddit:{post['id']}",
            title=post.get("title", ""),
            url=permalink if is_self else (external_url or permalink),
            content=content,
            author=post.get("author"),
            score=post.get("score", 0),
            published_at=datetime.fromtimestamp(post.get("created_utc", 0), tz=timezone.utc),
            extra={
                "subreddit": post.get("subreddit"),
                "num_comments": post.get("num_comments", 0),
                "permalink": permalink,
            },
        )

    async def close(self) -> None:
        await self._client.aclose()
