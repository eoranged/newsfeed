from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from newsfeed.database import get_session
from newsfeed.models import User
from newsfeed.web.auth import create_access_token, hash_password, verify_password
from newsfeed.web.deps import get_optional_user

router = APIRouter()
templates = Jinja2Templates(directory="src/newsfeed/web/templates")


@router.get("/login", response_class=HTMLResponse)
async def login_page(
    request: Request,
    user: User | None = Depends(get_optional_user),
):
    if user:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    session: AsyncSession = Depends(get_session),
):
    user = (
        await session.execute(select(User).where(User.username == username))
    ).scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            "login.html", {"request": request, "error": "Invalid username or password"}, status_code=400
        )
    token = create_access_token(user.id)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("access_token", token, httponly=True, max_age=30 * 24 * 3600)
    return response


@router.get("/register", response_class=HTMLResponse)
async def register_page(
    request: Request,
    user: User | None = Depends(get_optional_user),
):
    if user:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse("register.html", {"request": request, "error": None})


@router.post("/register")
async def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    session: AsyncSession = Depends(get_session),
):
    existing = (
        await session.execute(select(User).where(User.username == username))
    ).scalar_one_or_none()
    if existing:
        return templates.TemplateResponse(
            "register.html", {"request": request, "error": "Username already taken"}, status_code=400
        )
    if len(username) < 3 or len(password) < 6:
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Username must be 3+ chars and password 6+ chars"},
            status_code=400,
        )
    user = User(username=username, password_hash=hash_password(password))
    session.add(user)
    await session.commit()
    token = create_access_token(user.id)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("access_token", token, httponly=True, max_age=30 * 24 * 3600)
    return response


@router.get("/logout")
async def logout():
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie("access_token")
    return response
