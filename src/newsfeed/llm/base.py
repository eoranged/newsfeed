from __future__ import annotations

from abc import ABC, abstractmethod

from newsfeed.config import settings


class LLMProvider(ABC):
    """Abstract base for LLM providers."""

    @abstractmethod
    async def complete(self, prompt: str, *, system: str = "", max_tokens: int = 1024) -> str:
        """Send a prompt and return the text completion."""

    async def close(self) -> None:
        """Clean up resources."""


def get_llm_provider() -> LLMProvider:
    """Factory that returns the configured LLM provider."""
    provider = settings.llm_provider.lower()
    if provider == "openai":
        from newsfeed.llm.openai_provider import OpenAIProvider

        return OpenAIProvider(api_key=settings.openai_api_key, model=settings.llm_model)
    if provider == "anthropic":
        from newsfeed.llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider(api_key=settings.anthropic_api_key, model=settings.llm_model)
    if provider == "ollama":
        from newsfeed.llm.ollama_provider import OllamaProvider

        return OllamaProvider(base_url=settings.ollama_base_url, model=settings.llm_model)
    raise ValueError(f"Unknown LLM provider: {provider}")
