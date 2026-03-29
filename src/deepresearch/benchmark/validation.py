from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from typing import Callable, Iterable
from urllib.parse import urlparse

import httpx
import typer

from .config import BenchmarkConfig
from .schemas import BenchmarkModelConfig


@dataclass
class ValidationResult:
    ok: bool
    checks: list[str]


def filter_models(models: Iterable[BenchmarkModelConfig], selected_model_ids: list[str] | None) -> list[BenchmarkModelConfig]:
    if not selected_model_ids:
        return list(models)
    wanted = {item.lower() for item in selected_model_ids}
    return [model for model in models if model.id.lower() in wanted]


def validate_benchmark_config(
    config: BenchmarkConfig,
    *,
    selected_model_ids: list[str] | None = None,
    allow_prompt_start_ollama: bool = False,
    progress: Callable[[str], None] | None = None,
) -> ValidationResult:
    checks: list[str] = []
    models = filter_models(config.resolved_models(), selected_model_ids)
    if not models:
        checks.append("No models matched the selected --model filters.")
        return ValidationResult(ok=False, checks=checks)

    for model in models:
        if _is_ollama_model(model):
            endpoint = _ollama_health_url(model.base_url)
            if _is_http_reachable(endpoint):
                checks.append(f"[ok] {model.id}: Ollama endpoint reachable at {endpoint}")
            else:
                checks.append(f"[warn] {model.id}: Ollama endpoint not reachable at {endpoint}")
                if allow_prompt_start_ollama and typer.confirm(f"Ollama is not reachable for {model.id}. Start `ollama serve` now?", default=True):
                    started = _start_ollama(progress)
                    if started and _wait_for_url(endpoint, timeout_seconds=20.0, progress=progress):
                        checks.append(f"[ok] {model.id}: Ollama started and became reachable")
                    else:
                        checks.append(f"[fail] {model.id}: Ollama did not become reachable after startup")
                else:
                    checks.append(f"[fail] {model.id}: Ollama required but not started")
        else:
            endpoint = _openai_compatible_health_url(model.base_url)
            if _is_http_reachable(endpoint):
                checks.append(f"[ok] {model.id}: endpoint reachable at {endpoint}")
            else:
                checks.append(f"[warn] {model.id}: endpoint not reachable at {endpoint}")
            if any(
                value is not None
                for value in (
                    config.runtime.thinking.planner,
                    config.runtime.thinking.extractor,
                    config.runtime.thinking.synthesizer,
                    config.runtime.thinking.judge,
                )
            ):
                checks.append(f"[ok] {model.id}: explicit thinking settings will be ignored for this endpoint")

    judge = config.resolved_judge()
    if judge and judge.enabled:
        checks.append(f"[ok] judge enabled: {judge.model}")
    elif judge and not judge.enabled:
        checks.append("[ok] judge configured but disabled")
    else:
        checks.append("[ok] no judge configured")

    ok = not any(item.startswith("[fail]") for item in checks)
    return ValidationResult(ok=ok, checks=checks)


def _is_ollama_model(model: BenchmarkModelConfig) -> bool:
    url = str(model.base_url).lower()
    return "11434" in url or (model.endpoint_label or "").lower().startswith("ollama")


def _ollama_health_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    root = f"{parsed.scheme}://{parsed.netloc}"
    return f"{root}/api/tags"


def _openai_compatible_health_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    root = f"{parsed.scheme}://{parsed.netloc}"
    return f"{root}/models"


def _is_http_reachable(url: str) -> bool:
    try:
        with httpx.Client(timeout=3.0) as client:
            response = client.get(url)
            return response.status_code < 500
    except Exception:
        return False


def _wait_for_url(url: str, *, timeout_seconds: float, progress: Callable[[str], None] | None = None) -> bool:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if _is_http_reachable(url):
            return True
        if progress:
            progress(f"[validate] waiting for {url}")
        time.sleep(1.0)
    return False


def _start_ollama(progress: Callable[[str], None] | None = None) -> bool:
    if progress:
        progress("[validate] starting `ollama serve`")
    try:
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return True
    except FileNotFoundError:
        if progress:
            progress("[validate] `ollama` executable not found on PATH")
        return False
