from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

from newsfeed.models import Source

logger = logging.getLogger(__name__)


@dataclass
class RawNewsItem:
    """Unified format for a news item from any source."""

    source_type: str
    external_id: str
    title: str
    url: str
    content: str | None = None
    author: str | None = None
    score: int = 0
    published_at: datetime | None = None
    extra: dict = field(default_factory=dict)


class Aggregator(ABC):
    """Base class for news source aggregators."""

    @abstractmethod
    async def fetch(self, source: Source) -> list[RawNewsItem]:
        """Fetch news items from the source. Returns items in common format."""

    async def close(self) -> None:
        """Clean up resources."""


def get_aggregator(source_type: str) -> Aggregator:
    """Factory returning the correct aggregator for a source type."""
    if source_type == "hackernews":
        from newsfeed.aggregator.hackernews import HackerNewsAggregator

        return HackerNewsAggregator()
    if source_type == "rss":
        from newsfeed.aggregator.rss import RSSAggregator

        return RSSAggregator()
    if source_type == "reddit":
        from newsfeed.aggregator.reddit import RedditAggregator

        return RedditAggregator()
    raise ValueError(f"Unknown source type: {source_type}")


def parse_source_config(source: Source) -> dict:
    """Parse JSON config from a Source model."""
    try:
        return json.loads(source.config) if source.config else {}
    except json.JSONDecodeError:
        logger.warning("Invalid JSON config for source %s", source.id)
        return {}
