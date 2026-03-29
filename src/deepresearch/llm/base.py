from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel, Field

from ..json_utils import parse_model_response

T = TypeVar("T", bound=BaseModel)


class LLMMetrics(BaseModel):
    requests: int = Field(default=0, ge=0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)


class LLMClient(ABC):
    @abstractmethod
    async def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        think: bool | None = None,
    ) -> str:
        raise NotImplementedError

    async def generate_structured(
        self,
        *,
        schema: type[T],
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1800,
        think: bool | None = None,
    ) -> T:
        schema_json = json.dumps(schema.model_json_schema(), indent=2, ensure_ascii=False)
        complete_system_prompt = (
            f"{system_prompt.strip()}\n\n"
            "You must return valid JSON only. Do not wrap it in prose.\n"
            f"JSON schema:\n{schema_json}"
        )
        response = await self.complete(
            system_prompt=complete_system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            think=think,
        )
        return parse_model_response(response, schema)

    async def close(self) -> None:
        return None

    def reset_metrics(self) -> None:
        return None

    def snapshot_metrics(self) -> LLMMetrics:
        return LLMMetrics()
