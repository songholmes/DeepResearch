from __future__ import annotations

from openai import AsyncOpenAI

from ..config import LLMConfig
from .base import LLMClient, LLMMetrics


class OpenAICompatibleLLM(LLMClient):
    def __init__(self, config: LLMConfig) -> None:
        self._config = config
        self._metrics = LLMMetrics()
        self._client = AsyncOpenAI(
            api_key=config.resolved_api_key(),
            base_url=str(config.base_url),
            timeout=config.timeout_seconds,
        )

    async def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        think: bool | None = None,
    ) -> str:
        request = {
            "model": self._config.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        use_max_completion_tokens = False
        use_explicit_thinking = self._config.supports_explicit_thinking_control() and think is not None
        while True:
            call = dict(request)
            if use_explicit_thinking:
                call["extra_body"] = {"think": think}
            if use_max_completion_tokens:
                call["max_completion_tokens"] = max_tokens
            else:
                call["max_tokens"] = max_tokens
            try:
                response = await self._client.chat.completions.create(**call)
                break
            except Exception as exc:
                if not use_max_completion_tokens and _should_retry_with_max_completion_tokens(exc):
                    use_max_completion_tokens = True
                    continue
                if use_explicit_thinking and _should_retry_without_explicit_thinking(exc):
                    use_explicit_thinking = False
                    continue
                raise
        usage = getattr(response, "usage", None)
        self._metrics.requests += 1
        if usage is not None:
            self._metrics.prompt_tokens += int(getattr(usage, "prompt_tokens", 0) or 0)
            self._metrics.completion_tokens += int(getattr(usage, "completion_tokens", 0) or 0)
            self._metrics.total_tokens += int(getattr(usage, "total_tokens", 0) or 0)
        return response.choices[0].message.content or ""

    async def close(self) -> None:
        await self._client.close()

    def reset_metrics(self) -> None:
        self._metrics = LLMMetrics()

    def snapshot_metrics(self) -> LLMMetrics:
        return self._metrics.model_copy(deep=True)


def _should_retry_with_max_completion_tokens(exc: Exception) -> bool:
    message = str(exc).lower()
    return "max_tokens" in message and "max_completion_tokens" in message


def _should_retry_without_explicit_thinking(exc: Exception) -> bool:
    message = str(exc).lower()
    return "think" in message and any(term in message for term in ("unsupported", "unknown", "invalid", "extra_body"))
