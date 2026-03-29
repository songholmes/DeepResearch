from __future__ import annotations

from types import SimpleNamespace

from deepresearch.config import LLMConfig
from deepresearch.llm.openai_compatible import OpenAICompatibleLLM


class FakeCreate:
    def __init__(self, *, fail_on_max_tokens: bool = True) -> None:
        self.calls: list[dict] = []
        self.fail_on_max_tokens = fail_on_max_tokens

    async def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail_on_max_tokens and "max_tokens" in kwargs:
            raise Exception("Unsupported parameter: 'max_tokens' is not supported with this model. Use 'max_completion_tokens' instead.")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )


class FakeChat:
    def __init__(self, create_callable) -> None:
        self.completions = SimpleNamespace(create=create_callable)


class FakeAsyncClient:
    def __init__(self, create_callable) -> None:
        self.chat = FakeChat(create_callable)

    async def close(self) -> None:
        return None


async def test_openai_compatible_retries_with_max_completion_tokens() -> None:
    client = OpenAICompatibleLLM(LLMConfig(model="gpt-5.4", api_key="fake", base_url="https://api.openai.com/v1"))
    fake_create = FakeCreate()
    client._client = FakeAsyncClient(fake_create)

    text = await client.complete(
        system_prompt="system",
        user_prompt="user",
        temperature=0.0,
        max_tokens=100,
        think=None,
    )

    assert text == '{"ok": true}'
    assert len(fake_create.calls) == 2
    assert "max_tokens" in fake_create.calls[0]
    assert "max_completion_tokens" in fake_create.calls[1]


async def test_openai_compatible_sends_think_only_to_supported_endpoints() -> None:
    client = OpenAICompatibleLLM(
        LLMConfig(
            model="qwen3.5:9b",
            api_key="fake",
            base_url="http://127.0.0.1:11434/v1",
            endpoint_label="ollama",
        )
    )
    fake_create = FakeCreate(fail_on_max_tokens=False)
    client._client = FakeAsyncClient(fake_create)

    await client.complete(
        system_prompt="system",
        user_prompt="user",
        temperature=0.0,
        max_tokens=100,
        think=True,
    )

    assert fake_create.calls[0]["extra_body"] == {"think": True}

    hosted_client = OpenAICompatibleLLM(
        LLMConfig(
            model="gpt-4o-mini",
            api_key="fake",
            base_url="https://api.openai.com/v1",
        )
    )
    hosted_create = FakeCreate(fail_on_max_tokens=False)
    hosted_client._client = FakeAsyncClient(hosted_create)

    await hosted_client.complete(
        system_prompt="system",
        user_prompt="user",
        temperature=0.0,
        max_tokens=100,
        think=True,
    )

    assert "extra_body" not in hosted_create.calls[0]
