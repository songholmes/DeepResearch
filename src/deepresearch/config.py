from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl


def _resolve_secret(value: str) -> str:
    if not value.startswith("env:"):
        return value
    env_name = value.split(":", 1)[1]
    resolved = os.getenv(env_name)
    if not resolved:
        raise ValueError(f"Environment variable '{env_name}' is not set.")
    return resolved


class LLMConfig(BaseModel):
    provider: Literal["openai_compatible"] = "openai_compatible"
    model: str
    base_url: HttpUrl | str = "https://api.openai.com/v1"
    api_key: str = "env:OPENAI_API_KEY"
    endpoint_label: str | None = None
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1800, ge=256, le=16000)
    timeout_seconds: float = Field(default=90.0, gt=0)

    def resolved_api_key(self) -> str:
        return _resolve_secret(self.api_key)

    def supports_explicit_thinking_control(self) -> bool:
        endpoint_label = (self.endpoint_label or "").strip().lower()
        if endpoint_label.startswith("ollama"):
            return True
        base_url = str(self.base_url).strip().lower()
        return "://127.0.0.1:11434" in base_url or "://localhost:11434" in base_url


class StageThinkingConfig(BaseModel):
    planner: bool | None = None
    extractor: bool | None = None
    synthesizer: bool | None = None
    judge: bool | None = None


class SearchConfig(BaseModel):
    provider: Literal["tavily"] = "tavily"
    api_key: str = "env:TAVILY_API_KEY"
    base_url: HttpUrl | str = "https://api.tavily.com/search"
    search_depth: Literal["basic", "advanced"] = "advanced"
    max_results_per_query: int = Field(default=5, ge=1, le=10)
    timeout_seconds: float = Field(default=45.0, gt=0)

    def resolved_api_key(self) -> str:
        return _resolve_secret(self.api_key)


class ResearchConfig(BaseModel):
    max_subquestions: int = Field(default=5, ge=1, le=10)
    max_queries: int = Field(default=6, ge=1, le=12)
    fetch_top_k: int = Field(default=10, ge=1, le=20)
    max_sources: int = Field(default=6, ge=1, le=12)
    min_source_chars: int = Field(default=500, ge=0)
    max_source_chars: int = Field(default=12000, ge=500)
    max_evidence_per_source: int = Field(default=5, ge=1, le=10)
    fetch_concurrency: int = Field(default=4, ge=1, le=16)
    extraction_concurrency: int = Field(default=3, ge=1, le=8)
    user_agent: str = "DeepResearchBot/0.1 (+https://example.local/deepresearch)"


class UIModelProfileConfig(BaseModel):
    id: str
    label: str
    description: str | None = None
    llm: LLMConfig


class UIConfig(BaseModel):
    title: str = "Deep Research Workbench"
    subtitle: str = "Plan, gather evidence, reconcile conflicts, and keep a working research thread."
    max_context_turns: int = Field(default=4, ge=0, le=12)
    model_profiles: list[UIModelProfileConfig] = Field(default_factory=list)


class AppConfig(BaseModel):
    llm: LLMConfig
    search: SearchConfig
    research: ResearchConfig = Field(default_factory=ResearchConfig)
    thinking: StageThinkingConfig = Field(default_factory=StageThinkingConfig)
    ui: UIConfig = Field(default_factory=UIConfig)


def load_config(path: str | Path) -> AppConfig:
    with Path(path).expanduser().open("rb") as handle:
        raw: dict[str, Any] = tomllib.load(handle)
    return AppConfig.model_validate(raw)
