from __future__ import annotations

from ..config import AppConfig, LLMConfig, StageThinkingConfig
from ..fetcher import HttpArticleFetcher
from ..llm.openai_compatible import OpenAICompatibleLLM
from ..pipeline.extractor import EvidenceExtractor
from ..pipeline.planner import ResearchPlanner
from ..pipeline.synthesizer import AnswerSynthesizer
from ..search.tavily import TavilySearchClient
from .schemas import BenchmarkModelConfig


def llm_config_from_benchmark(model: BenchmarkModelConfig) -> LLMConfig:
    return LLMConfig(
        provider=model.provider,
        model=model.model,
        base_url=model.base_url,
        api_key=model.api_key,
        endpoint_label=model.endpoint_label,
        temperature=model.temperature,
        max_tokens=model.max_tokens,
        timeout_seconds=model.timeout_seconds,
    )


def app_config_with_model(
    base: AppConfig,
    model: BenchmarkModelConfig,
    thinking: StageThinkingConfig | None = None,
) -> AppConfig:
    return base.model_copy(
        update={
            "llm": llm_config_from_benchmark(model),
            "research": base.research.model_copy(
                update={
                    "max_sources": min(base.research.max_sources, 12),
                }
            ),
            "thinking": thinking or base.thinking,
        },
        deep=True,
    )


def build_pipeline_components(
    base_config: AppConfig,
    model: BenchmarkModelConfig,
    thinking: StageThinkingConfig | None = None,
) -> tuple[
    OpenAICompatibleLLM,
    ResearchPlanner,
    EvidenceExtractor,
    AnswerSynthesizer,
]:
    app_config = app_config_with_model(base_config, model, thinking)
    llm = OpenAICompatibleLLM(app_config.llm)
    return (
        llm,
        ResearchPlanner(llm, app_config.llm, app_config.research, app_config.thinking),
        EvidenceExtractor(llm, app_config.llm, app_config.research, app_config.thinking),
        AnswerSynthesizer(llm, app_config.llm, app_config.thinking),
    )


def build_reference_retrieval_components(base_config: AppConfig) -> tuple[
    OpenAICompatibleLLM,
    ResearchPlanner,
    TavilySearchClient,
    HttpArticleFetcher,
]:
    llm = OpenAICompatibleLLM(base_config.llm)
    planner = ResearchPlanner(llm, base_config.llm, base_config.research, base_config.thinking)
    search = TavilySearchClient(base_config.search)
    fetcher = HttpArticleFetcher(base_config.research)
    return llm, planner, search, fetcher
