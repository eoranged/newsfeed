from __future__ import annotations

from openai import AsyncOpenAI

from newsfeed.llm.base import LLMProvider


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        self._client = AsyncOpenAI(api_key=api_key)
        self._model = model

    async def complete(self, prompt: str, *, system: str = "", max_tokens: int = 1024) -> str:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        response = await self._client.chat.completions.create(
            model=self._model, messages=messages, max_tokens=max_tokens, temperature=0.3
        )
        return response.choices[0].message.content or ""

    async def close(self) -> None:
        await self._client.close()
