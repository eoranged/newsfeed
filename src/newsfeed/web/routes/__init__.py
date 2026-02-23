from fastapi import APIRouter

from newsfeed.web.routes.auth_routes import router as auth_router
from newsfeed.web.routes.news import router as news_router
from newsfeed.web.routes.profile import router as profile_router
from newsfeed.web.routes.sources import router as sources_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(news_router)
router.include_router(sources_router)
router.include_router(profile_router)
