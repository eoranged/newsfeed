from __future__ import annotations

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from newsfeed.database import get_session
from newsfeed.models import User
from newsfeed.web.auth import decode_access_token


async def get_current_user(
    session: AsyncSession = Depends(get_session),
    token: str | None = Cookie(None, alias="access_token"),
) -> User:
    """Extract current user from cookie token."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/login"},
        )
    user_id = decode_access_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/login"},
        )
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/login"},
        )
    return user


async def get_optional_user(
    session: AsyncSession = Depends(get_session),
    token: str | None = Cookie(None, alias="access_token"),
) -> User | None:
    """Extract current user, returning None if not authenticated."""
    if not token:
        return None
    user_id = decode_access_token(token)
    if user_id is None:
        return None
    return (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
