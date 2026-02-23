from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "NEWSFEED_", "env_file": ".env", "extra": "ignore"}

    # Database
    database_url: str = "sqlite+aiosqlite:///./newsfeed.db"

    # Web
    secret_key: str = "change-me-in-production"
    host: str = "0.0.0.0"
    port: int = 8000

    # LLM
    llm_provider: str = "ollama"  # ollama | openai | anthropic
    llm_model: str = "llama3"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    # Telegram
    telegram_bot_token: str = ""
    telegram_webhook_url: str = ""

    # Aggregation
    aggregation_interval_minutes: int = 60
    news_retention_days: int = 7

    # Reddit (optional, for higher rate limits)
    reddit_client_id: str = ""
    reddit_client_secret: str = ""


settings = Settings()
