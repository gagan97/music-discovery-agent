"""DeepSeek LLM provider.

DeepSeek exposes an OpenAI-compatible Chat Completions API, so we reuse the
``openai`` SDK and only override ``base_url``.
"""

from openai import AsyncOpenAI

from app.services.llm.base import BaseLLMProvider


class DeepSeekProvider(BaseLLMProvider):
    def __init__(
        self,
        api_key: str,
        model: str = "deepseek-chat",
        base_url: str = "https://api.deepseek.com",
    ) -> None:
        self._client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        self._model = model

    async def generate(self, prompt: str) -> str:
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
        )
        return response.choices[0].message.content or ""
