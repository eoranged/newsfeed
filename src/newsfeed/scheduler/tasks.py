from __future__ import annotations

import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from newsfeed.config import settings
from newsfeed.processor.pipeline import ProcessorPipeline

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()
_pipeline = ProcessorPipeline()


async def run_pipeline() -> None:
    """Run the aggregation and processing pipeline."""
    try:
        await _pipeline.run()
    except Exception:
        logger.error("Pipeline run failed", exc_info=True)


async def send_telegram_notifications() -> None:
    """Send pending news to Telegram users."""
    try:
        from newsfeed.bot.telegram_bot import send_pending_notifications

        await send_pending_notifications()
    except Exception:
        logger.error("Telegram notification run failed", exc_info=True)


def start_scheduler() -> None:
    """Start the background scheduler with configured intervals."""
    scheduler.add_job(
        run_pipeline,
        "interval",
        minutes=settings.aggregation_interval_minutes,
        id="aggregation_pipeline",
        replace_existing=True,
    )
    if settings.telegram_bot_token:
        scheduler.add_job(
            send_telegram_notifications,
            "interval",
            minutes=max(settings.aggregation_interval_minutes // 2, 5),
            id="telegram_notifications",
            replace_existing=True,
        )
    scheduler.start()
    logger.info(
        "Scheduler started: aggregation every %d minutes", settings.aggregation_interval_minutes
    )

    # Run pipeline once on startup (in background)
    asyncio.get_event_loop().create_task(run_pipeline())


def stop_scheduler() -> None:
    """Shutdown the scheduler."""
    scheduler.shutdown(wait=False)
