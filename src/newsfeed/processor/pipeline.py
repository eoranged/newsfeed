from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from newsfeed.aggregator import Aggregator, RawNewsItem, get_aggregator
from newsfeed.config import settings
from newsfeed.database import async_session
from newsfeed.llm import LLMProvider, get_llm_provider
from newsfeed.models import NewsItem, Source, UserNewsItem
from newsfeed.processor.dedup import deduplicate
from newsfeed.processor.enricher import enrich_item
from newsfeed.processor.tagger import summarize_and_tag

logger = logging.getLogger(__name__)


class ProcessorPipeline:
    """Orchestrates the full aggregation and processing pipeline."""

    def __init__(self) -> None:
        self._llm: LLMProvider | None = None

    async def run(self) -> None:
        """Execute full pipeline: aggregate -> store -> process -> cleanup."""
        logger.info("Starting pipeline run")
        async with async_session() as session:
            await self._aggregate(session)
            await session.commit()

        async with async_session() as session:
            await self._process_unprocessed(session)
            await session.commit()

        async with async_session() as session:
            await self._cleanup_old(session)
            await session.commit()
        logger.info("Pipeline run complete")

    async def _aggregate(self, session: AsyncSession) -> None:
        """Fetch news from all enabled sources and store new items."""
        sources = (await session.execute(select(Source).where(Source.enabled.is_(True)))).scalars().all()
        logger.info("Aggregating from %d sources", len(sources))

        aggregators: dict[str, Aggregator] = {}
        try:
            for source in sources:
                if source.source_type not in aggregators:
                    aggregators[source.source_type] = get_aggregator(source.source_type)

                aggregator = aggregators[source.source_type]
                try:
                    raw_items = await aggregator.fetch(source)
                    await self._store_items(session, raw_items)
                    logger.info(
                        "Source %s (%s): fetched %d items",
                        source.name, source.source_type, len(raw_items),
                    )
                except Exception:
                    logger.error("Failed to aggregate source %s", source.name, exc_info=True)
        finally:
            for agg in aggregators.values():
                await agg.close()

    async def _store_items(self, session: AsyncSession, raw_items: list[RawNewsItem]) -> None:
        """Store raw items, skipping duplicates by external_id."""
        for raw in raw_items:
            existing = (
                await session.execute(
                    select(NewsItem).where(
                        NewsItem.source_type == raw.source_type,
                        NewsItem.external_id == raw.external_id,
                    )
                )
            ).scalar_one_or_none()
            if existing:
                # Update score if changed
                if raw.score and raw.score != existing.score:
                    existing.score = raw.score
                continue

            item = NewsItem(
                source_type=raw.source_type,
                external_id=raw.external_id,
                title=raw.title,
                url=raw.url,
                content=raw.content,
                author=raw.author,
                score=raw.score,
                published_at=raw.published_at,
                processed=False,
            )
            session.add(item)

    async def _process_unprocessed(self, session: AsyncSession) -> None:
        """Process items that haven't been processed yet: dedup, enrich, summarize, tag."""
        items = (
            await session.execute(
                select(NewsItem).where(NewsItem.processed.is_(False)).limit(100)
            )
        ).scalars().all()

        if not items:
            logger.info("No unprocessed items")
            return

        logger.info("Processing %d items", len(items))

        # Deduplicate against existing items
        all_items = (await session.execute(select(NewsItem))).scalars().all()
        to_remove = deduplicate(items, all_items)
        for item in to_remove:
            await session.delete(item)
        items = [i for i in items if i not in to_remove]

        # Initialize LLM for summarization and tagging
        if self._llm is None:
            self._llm = get_llm_provider()

        for item in items:
            try:
                # Enrich: fetch full content if missing
                if not item.content:
                    item.content = await enrich_item(item.url)

                # Summarize and tag via LLM
                summary, tags = await summarize_and_tag(self._llm, item)
                item.summary = summary
                item.tags = json.dumps(tags)
                item.processed = True
            except Exception:
                logger.error("Failed to process item %s", item.id, exc_info=True)
                # Mark processed to avoid retrying indefinitely
                item.processed = True

        # Link processed items to users who have matching sources
        await self._link_items_to_users(session, items)

    async def _link_items_to_users(
        self, session: AsyncSession, items: list[NewsItem]
    ) -> None:
        """Create UserNewsItem records linking processed items to users with matching sources."""
        sources = (
            await session.execute(select(Source).where(Source.enabled.is_(True)))
        ).scalars().all()

        # Map source_type -> set of user_ids
        type_users: dict[str, set[int]] = {}
        for src in sources:
            type_users.setdefault(src.source_type, set()).add(src.user_id)

        for item in items:
            user_ids = type_users.get(item.source_type, set())
            for uid in user_ids:
                existing = (
                    await session.execute(
                        select(UserNewsItem).where(
                            UserNewsItem.user_id == uid,
                            UserNewsItem.news_item_id == item.id,
                        )
                    )
                ).scalar_one_or_none()
                if not existing:
                    session.add(UserNewsItem(user_id=uid, news_item_id=item.id))

    async def _cleanup_old(self, session: AsyncSession) -> None:
        """Remove items older than retention period."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=settings.news_retention_days)
        old_items = (
            await session.execute(select(NewsItem).where(NewsItem.fetched_at < cutoff))
        ).scalars().all()
        if old_items:
            old_ids = [i.id for i in old_items]
            await session.execute(
                delete(UserNewsItem).where(UserNewsItem.news_item_id.in_(old_ids))
            )
            for item in old_items:
                await session.delete(item)
            logger.info("Cleaned up %d old items", len(old_items))

    async def close(self) -> None:
        if self._llm:
            await self._llm.close()
