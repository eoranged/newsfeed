from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession

from newsfeed.database import engine
from newsfeed.models import Base
from newsfeed.scheduler.tasks import start_scheduler, stop_scheduler
from newsfeed.web.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables on startup
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    start_scheduler()
    yield
    stop_scheduler()
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title="Newsfeed", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory="src/newsfeed/web/static"), name="static")
    app.include_router(router)

    @app.exception_handler(303)
    async def redirect_handler(request: Request, exc):
        return RedirectResponse(exc.headers.get("Location", "/login"), status_code=303)

    return app
