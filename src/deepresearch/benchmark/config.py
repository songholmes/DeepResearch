from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ..config import StageThinkingConfig
from .schemas import BenchmarkManifest, BenchmarkModelConfig, BenchmarkWeights, JudgeConfig


def _resolve_secret(value: str) -> str:
    if not value.startswith("env:"):
        return value
    env_name = value.split(":", 1)[1]
    resolved = os.getenv(env_name)
    if not resolved:
        raise ValueError(f"Environment variable '{env_name}' is not set.")
    return resolved


class BenchmarkPaths(BaseModel):
    artifacts_dir: str = "benchmark_artifacts/default"
    questions_path: str | None = None
    rubrics_path: str | None = None


class PrepareConfig(BaseModel):
    reference_app_config: str
    top_k: int = Field(default=12, ge=1, le=20)
    overwrite: bool = False


class RuntimeConfig(BaseModel):
    seed: int = 42
    max_sources: int = Field(default=6, ge=1, le=12)
    max_source_chars: int = Field(default=12000, ge=500)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    calibration_samples_per_model: int = Field(default=10, ge=1, le=50)
    thinking: StageThinkingConfig = Field(default_factory=StageThinkingConfig)


class BenchmarkConfig(BaseModel):
    paths: BenchmarkPaths
    prepare: PrepareConfig
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    models: list[BenchmarkModelConfig]
    judge: JudgeConfig | None = None
    weights: BenchmarkWeights = Field(default_factory=BenchmarkWeights)

    def resolved_models(self) -> list[BenchmarkModelConfig]:
        models: list[BenchmarkModelConfig] = []
        for model in self.models:
            models.append(model.model_copy(update={"api_key": _resolve_secret(model.api_key)}))
        return models

    def resolved_judge(self) -> JudgeConfig | None:
        if not self.judge:
            return None
        return self.judge.model_copy(update={"api_key": _resolve_secret(self.judge.api_key)})

    def build_manifest(self, questions_path: str, rubrics_path: str) -> BenchmarkManifest:
        return BenchmarkManifest(
            models=self.models,
            judge=self.judge,
            questions_path=questions_path,
            rubrics_path=rubrics_path,
            artifacts_dir=self.paths.artifacts_dir,
            runtime_thinking=self.runtime.thinking,
        )


def load_benchmark_config(path: str | Path) -> BenchmarkConfig:
    with Path(path).expanduser().open("rb") as handle:
        raw: dict[str, Any] = tomllib.load(handle)
    return BenchmarkConfig.model_validate(raw)
