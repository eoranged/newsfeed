from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from newsfeed.database import get_session
from newsfeed.models import NewsItem, UserNewsItem, User
from newsfeed.web.deps import get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="src/newsfeed/web/templates")


@router.get("/", response_class=HTMLResponse)
async def news_feed(
    request: Request,
    tag: str | None = Query(None),
    source: str | None = Query(None),
    page: int = Query(1, ge=1),
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    per_page = 20
    offset = (page - 1) * per_page

    query = (
        select(UserNewsItem)
        .options(joinedload(UserNewsItem.news_item))
        .where(UserNewsItem.user_id == user.id)
        .join(NewsItem)
        .where(NewsItem.processed.is_(True))
    )

    if source:
        query = query.where(NewsItem.source_type == source)
    if tag:
        query = query.where(NewsItem.tags.contains(f'"{tag}"'))

    query = query.order_by(NewsItem.published_at.desc().nullslast(), NewsItem.id.desc())
    items = (await session.execute(query.offset(offset).limit(per_page + 1))).scalars().all()

    has_next = len(items) > per_page
    items = items[:per_page]

    # Collect all available tags for filter
    all_tags = set()
    for ui in items:
        try:
            for t in json.loads(ui.news_item.tags):
                all_tags.add(t)
        except (json.JSONDecodeError, TypeError):
            pass

    return templates.TemplateResponse(
        "feed.html",
        {
            "request": request,
            "user": user,
            "items": items,
            "all_tags": sorted(all_tags),
            "current_tag": tag,
            "current_source": source,
            "page": page,
            "has_next": has_next,
        },
    )


@router.post("/news/{item_id}/like")
async def toggle_like(
    item_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    user_item = (
        await session.execute(
            select(UserNewsItem).where(
                UserNewsItem.user_id == user.id,
                UserNewsItem.news_item_id == item_id,
            )
        )
    ).scalar_one_or_none()
    if user_item:
        user_item.liked = not user_item.liked
        await session.commit()
        liked = user_item.liked
    else:
        ui = UserNewsItem(user_id=user.id, news_item_id=item_id, liked=True)
        session.add(ui)
        await session.commit()
        liked = True
    return {"liked": liked}


@router.get("/liked", response_class=HTMLResponse)
async def liked_news(
    request: Request,
    q: str | None = Query(None),
    page: int = Query(1, ge=1),
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    per_page = 20
    offset = (page - 1) * per_page

    query = (
        select(UserNewsItem)
        .options(joinedload(UserNewsItem.news_item))
        .where(UserNewsItem.user_id == user.id, UserNewsItem.liked.is_(True))
        .join(NewsItem)
    )

    if q:
        search = f"%{q}%"
        query = query.where(
            NewsItem.title.ilike(search) | NewsItem.summary.ilike(search)
        )

    query = query.order_by(UserNewsItem.created_at.desc())
    items = (await session.execute(query.offset(offset).limit(per_page + 1))).scalars().all()

    has_next = len(items) > per_page
    items = items[:per_page]

    return templates.TemplateResponse(
        "liked.html",
        {
            "request": request,
            "user": user,
            "items": items,
            "search_query": q or "",
            "page": page,
            "has_next": has_next,
        },
    )
