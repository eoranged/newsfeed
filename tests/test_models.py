import pytest
from sqlalchemy import select

from newsfeed.models import NewsItem, Source, User, UserNewsItem
from newsfeed.web.auth import hash_password, verify_password


@pytest.mark.asyncio
async def test_create_user(db_session):
    user = User(username="testuser", password_hash=hash_password("secret"))
    db_session.add(user)
    await db_session.commit()

    result = (await db_session.execute(select(User).where(User.username == "testuser"))).scalar_one()
    assert result.username == "testuser"
    assert verify_password("secret", result.password_hash)
    assert result.telegram_deeplink_token is not None


@pytest.mark.asyncio
async def test_create_source(db_session):
    user = User(username="testuser", password_hash="hash")
    db_session.add(user)
    await db_session.commit()

    source = Source(
        user_id=user.id,
        source_type="hackernews",
        name="HN Top",
        config='{"feed": "top", "limit": 30}',
    )
    db_session.add(source)
    await db_session.commit()

    result = (await db_session.execute(select(Source).where(Source.user_id == user.id))).scalar_one()
    assert result.source_type == "hackernews"
    assert result.enabled is True


@pytest.mark.asyncio
async def test_news_item_and_like(db_session):
    user = User(username="testuser", password_hash="hash")
    db_session.add(user)
    await db_session.commit()

    item = NewsItem(
        source_type="hackernews",
        external_id="123",
        title="Test News",
        url="https://example.com",
        tags='["python", "ai"]',
    )
    db_session.add(item)
    await db_session.commit()

    user_item = UserNewsItem(user_id=user.id, news_item_id=item.id, liked=True)
    db_session.add(user_item)
    await db_session.commit()

    result = (
        await db_session.execute(
            select(UserNewsItem).where(UserNewsItem.user_id == user.id, UserNewsItem.liked.is_(True))
        )
    ).scalar_one()
    assert result.news_item_id == item.id
