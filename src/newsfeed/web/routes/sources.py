from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from newsfeed.database import get_session
from newsfeed.models import Source, User
from newsfeed.web.deps import get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="src/newsfeed/web/templates")


@router.get("/sources", response_class=HTMLResponse)
async def sources_page(
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    sources = (
        await session.execute(select(Source).where(Source.user_id == user.id).order_by(Source.id))
    ).scalars().all()
    return templates.TemplateResponse(
        "sources.html", {"request": request, "user": user, "sources": sources}
    )


@router.post("/sources/add")
async def add_source(
    source_type: str = Form(...),
    name: str = Form(...),
    config_json: str = Form("{}"),
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    # Validate JSON
    try:
        json.loads(config_json)
    except json.JSONDecodeError:
        config_json = "{}"

    source = Source(
        user_id=user.id,
        source_type=source_type,
        name=name,
        config=config_json,
        enabled=True,
    )
    session.add(source)
    await session.commit()
    return RedirectResponse("/sources", status_code=303)


@router.post("/sources/{source_id}/toggle")
async def toggle_source(
    source_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    source = (
        await session.execute(
            select(Source).where(Source.id == source_id, Source.user_id == user.id)
        )
    ).scalar_one_or_none()
    if source:
        source.enabled = not source.enabled
        await session.commit()
        return {"enabled": source.enabled}
    return {"error": "not found"}


@router.post("/sources/{source_id}/delete")
async def delete_source(
    source_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    source = (
        await session.execute(
            select(Source).where(Source.id == source_id, Source.user_id == user.id)
        )
    ).scalar_one_or_none()
    if source:
        await session.delete(source)
        await session.commit()
    return RedirectResponse("/sources", status_code=303)
