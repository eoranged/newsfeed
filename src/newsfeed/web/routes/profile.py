from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from newsfeed.config import settings
from newsfeed.database import get_session
from newsfeed.models import User, UserTagSubscription
from newsfeed.web.deps import get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="src/newsfeed/web/templates")


@router.get("/profile", response_class=HTMLResponse)
async def profile_page(
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    tag_subs = (
        await session.execute(
            select(UserTagSubscription).where(UserTagSubscription.user_id == user.id)
        )
    ).scalars().all()

    # Build Telegram deeplink
    telegram_link = ""
    if settings.telegram_bot_token:
        # Extract bot username from token (or use a configured value)
        telegram_link = f"https://t.me/?start={user.telegram_deeplink_token}"

    return templates.TemplateResponse(
        "profile.html",
        {
            "request": request,
            "user": user,
            "tag_subscriptions": tag_subs,
            "telegram_linked": user.telegram_id is not None,
            "telegram_link": telegram_link,
        },
    )


@router.post("/profile/tags/add")
async def add_tag_subscription(
    tag: str = Form(...),
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    tag = tag.lower().strip()
    if not tag:
        return RedirectResponse("/profile", status_code=303)

    existing = (
        await session.execute(
            select(UserTagSubscription).where(
                UserTagSubscription.user_id == user.id,
                UserTagSubscription.tag == tag,
            )
        )
    ).scalar_one_or_none()
    if not existing:
        session.add(UserTagSubscription(user_id=user.id, tag=tag, notify_telegram=True))
        await session.commit()
    return RedirectResponse("/profile", status_code=303)


@router.post("/profile/tags/{sub_id}/delete")
async def delete_tag_subscription(
    sub_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    sub = (
        await session.execute(
            select(UserTagSubscription).where(
                UserTagSubscription.id == sub_id,
                UserTagSubscription.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if sub:
        await session.delete(sub)
        await session.commit()
    return RedirectResponse("/profile", status_code=303)


@router.post("/profile/tags/{sub_id}/toggle")
async def toggle_tag_notification(
    sub_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    sub = (
        await session.execute(
            select(UserTagSubscription).where(
                UserTagSubscription.id == sub_id,
                UserTagSubscription.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if sub:
        sub.notify_telegram = not sub.notify_telegram
        await session.commit()
        return {"notify_telegram": sub.notify_telegram}
    return {"error": "not found"}
