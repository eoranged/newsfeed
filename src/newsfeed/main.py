from __future__ import annotations

import asyncio
import logging
import sys

import uvicorn

from newsfeed.config import settings


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    # Quiet noisy loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def main() -> None:
    setup_logging()
    logger = logging.getLogger(__name__)

    mode = sys.argv[1] if len(sys.argv) > 1 else "web"

    if mode == "web":
        logger.info("Starting web server on %s:%s", settings.host, settings.port)
        uvicorn.run(
            "newsfeed.web.app:create_app",
            host=settings.host,
            port=settings.port,
            factory=True,
            reload=False,
        )
    elif mode == "bot":
        logger.info("Starting Telegram bot in polling mode")
        from newsfeed.bot.telegram_bot import create_bot_app

        bot_app = create_bot_app()
        if bot_app:
            bot_app.run_polling()
        else:
            logger.error("Telegram bot token not configured")
            sys.exit(1)
    elif mode == "pipeline":
        logger.info("Running pipeline once")
        from newsfeed.processor.pipeline import ProcessorPipeline

        async def run():
            pipeline = ProcessorPipeline()
            try:
                # Create tables first
                from newsfeed.database import engine
                from newsfeed.models import Base

                async with engine.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)
                await pipeline.run()
            finally:
                await pipeline.close()

        asyncio.run(run())
    else:
        print(f"Unknown mode: {mode}")
        print("Usage: newsfeed [web|bot|pipeline]")
        sys.exit(1)


if __name__ == "__main__":
    main()
