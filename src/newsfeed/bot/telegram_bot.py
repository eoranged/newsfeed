from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import joinedload
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from newsfeed.config import settings
from newsfeed.database import async_session
from newsfeed.models import NewsItem, User, UserNewsItem, UserTagSubscription

logger = logging.getLogger(__name__)

_app: Application | None = None


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command, including deeplink for account linking."""
    if not update.effective_user or not update.message:
        return

    telegram_id = update.effective_user.id

    # Check for deeplink token
    if context.args:
        token = context.args[0]
        async with async_session() as session:
            user = (
                await session.execute(
                    select(User).where(User.telegram_deeplink_token == token)
                )
            ).scalar_one_or_none()
            if user:
                user.telegram_id = telegram_id
                await session.commit()
                await update.message.reply_text(
                    f"Account linked successfully! Welcome, {user.username}.\n\n"
                    "You'll receive news notifications for your subscribed tags.\n"
                    "Use /tags to manage subscriptions, /search to search news."
                )
                return
            else:
                await update.message.reply_text(
                    "Invalid or expired link. Please generate a new link from your profile."
                )
                return

    # Check if already linked
    async with async_session() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == telegram_id))
        ).scalar_one_or_none()
        if user:
            await update.message.reply_text(
                f"Welcome back, {user.username}!\n\n"
                "/tags - Manage tag subscriptions\n"
                "/search <query> - Search news\n"
                "/latest - Show latest news"
            )
        else:
            await update.message.reply_text(
                "Welcome to Newsfeed Bot!\n\n"
                "To link your account, use the deeplink from your profile page.\n"
                "Visit your Newsfeed profile and click 'Link Telegram'."
            )


async def tags_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show and manage tag subscriptions."""
    if not update.effective_user or not update.message:
        return

    async with async_session() as session:
        user = (
            await session.execute(
                select(User).where(User.telegram_id == update.effective_user.id)
            )
        ).scalar_one_or_none()
        if not user:
            await update.message.reply_text("Please link your account first via the web app.")
            return

        subs = (
            await session.execute(
                select(UserTagSubscription).where(UserTagSubscription.user_id == user.id)
            )
        ).scalars().all()

        if not subs:
            await update.message.reply_text(
                "No tag subscriptions. Add them from your profile page."
            )
            return

        text = "Your tag subscriptions:\n\n"
        for sub in subs:
            status = "ON" if sub.notify_telegram else "OFF"
            text += f"  #{sub.tag} - Notifications: {status}\n"
        text += "\nManage subscriptions from your web profile."
        await update.message.reply_text(text)


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Search news by keyword."""
    if not update.effective_user or not update.message:
        return

    if not context.args:
        await update.message.reply_text("Usage: /search <keyword>")
        return

    query = " ".join(context.args)

    async with async_session() as session:
        user = (
            await session.execute(
                select(User).where(User.telegram_id == update.effective_user.id)
            )
        ).scalar_one_or_none()
        if not user:
            await update.message.reply_text("Please link your account first.")
            return

        search = f"%{query}%"
        items = (
            await session.execute(
                select(NewsItem)
                .where(
                    NewsItem.processed.is_(True),
                    NewsItem.title.ilike(search) | NewsItem.summary.ilike(search),
                )
                .order_by(NewsItem.published_at.desc().nullslast())
                .limit(10)
            )
        ).scalars().all()

        if not items:
            await update.message.reply_text(f'No results for "{query}".')
            return

        text = f'Search results for "{query}":\n\n'
        for item in items:
            tags = ""
            try:
                tag_list = json.loads(item.tags)
                if tag_list:
                    tags = " " + " ".join(f"#{t}" for t in tag_list)
            except (json.JSONDecodeError, TypeError):
                pass
            text += f"[{item.source_type}] {item.title}{tags}\n{item.url}\n\n"

        await update.message.reply_text(text, disable_web_page_preview=True)


async def latest_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show latest news items."""
    if not update.effective_user or not update.message:
        return

    async with async_session() as session:
        user = (
            await session.execute(
                select(User).where(User.telegram_id == update.effective_user.id)
            )
        ).scalar_one_or_none()
        if not user:
            await update.message.reply_text("Please link your account first.")
            return

        items = (
            await session.execute(
                select(UserNewsItem)
                .options(joinedload(UserNewsItem.news_item))
                .where(UserNewsItem.user_id == user.id)
                .join(NewsItem)
                .where(NewsItem.processed.is_(True))
                .order_by(NewsItem.published_at.desc().nullslast())
                .limit(10)
            )
        ).scalars().all()

        if not items:
            await update.message.reply_text("No news yet. Configure sources in the web app.")
            return

        text = "Latest news:\n\n"
        for ui in items:
            item = ui.news_item
            tags = ""
            try:
                tag_list = json.loads(item.tags)
                if tag_list:
                    tags = " " + " ".join(f"#{t}" for t in tag_list)
            except (json.JSONDecodeError, TypeError):
                pass
            text += f"[{item.source_type}] {item.title}{tags}\n{item.url}\n\n"

        await update.message.reply_text(text, disable_web_page_preview=True)


async def send_pending_notifications() -> None:
    """Send unsent news items to Telegram users based on their tag subscriptions."""
    async with async_session() as session:
        # Get all users with telegram linked and tag subscriptions
        users = (
            await session.execute(
                select(User).where(User.telegram_id.isnot(None))
            )
        ).scalars().all()

        for user in users:
            try:
                await _send_user_notifications(session, user)
            except Exception:
                logger.error("Failed to send notifications to user %s", user.id, exc_info=True)

        await session.commit()


async def _send_user_notifications(session, user: User) -> None:
    """Send pending news notifications to a single user."""
    if not user.telegram_id or not _app:
        return

    # Get user's active tag subscriptions
    subs = (
        await session.execute(
            select(UserTagSubscription).where(
                UserTagSubscription.user_id == user.id,
                UserTagSubscription.notify_telegram.is_(True),
            )
        )
    ).scalars().all()
    if not subs:
        return

    subscribed_tags = {sub.tag for sub in subs}

    # Get unsent news items for this user
    unsent = (
        await session.execute(
            select(UserNewsItem)
            .options(joinedload(UserNewsItem.news_item))
            .where(
                UserNewsItem.user_id == user.id,
                UserNewsItem.sent_telegram.is_(False),
            )
            .join(NewsItem)
            .where(NewsItem.processed.is_(True))
            .limit(20)
        )
    ).scalars().all()

    for ui in unsent:
        item = ui.news_item
        try:
            item_tags = set(json.loads(item.tags)) if item.tags else set()
        except (json.JSONDecodeError, TypeError):
            item_tags = set()

        # Only send if item matches at least one subscribed tag
        if not item_tags.intersection(subscribed_tags):
            ui.sent_telegram = True  # Mark as sent to avoid checking again
            continue

        matching_tags = " ".join(f"#{t}" for t in item_tags.intersection(subscribed_tags))

        text = f"<b>{item.title}</b>\n"
        if item.summary:
            text += f"\n{item.summary}\n"
        text += f"\n{matching_tags}\n"
        text += f"\n<a href=\"{item.url}\">Read more</a>"

        try:
            await _app.bot.send_message(
                chat_id=user.telegram_id,
                text=text,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
            ui.sent_telegram = True
        except Exception:
            logger.warning("Failed to send message to telegram %s", user.telegram_id, exc_info=True)
            break  # Stop trying for this user if sending fails


def create_bot_app() -> Application | None:
    """Create and configure the Telegram bot application."""
    global _app
    if not settings.telegram_bot_token:
        logger.info("Telegram bot token not configured, skipping bot setup")
        return None

    _app = Application.builder().token(settings.telegram_bot_token).build()
    _app.add_handler(CommandHandler("start", start_command))
    _app.add_handler(CommandHandler("tags", tags_command))
    _app.add_handler(CommandHandler("search", search_command))
    _app.add_handler(CommandHandler("latest", latest_command))

    return _app
