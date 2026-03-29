from __future__ import annotations

from .config import AppConfig, LLMConfig
from .engine import DeepResearchEngine
from .fetcher import HttpArticleFetcher
from .llm.openai_compatible import OpenAICompatibleLLM
from .pipeline.extractor import EvidenceExtractor
from .pipeline.planner import ResearchPlanner
from .pipeline.synthesizer import AnswerSynthesizer
from .search.tavily import TavilySearchClient


def build_engine(config: AppConfig) -> DeepResearchEngine:
    llm = OpenAICompatibleLLM(config.llm)
    search = TavilySearchClient(config.search)
    fetcher = HttpArticleFetcher(config.research)
    planner = ResearchPlanner(llm, config.llm, config.research, config.thinking)
    extractor = EvidenceExtractor(llm, config.llm, config.research, config.thinking)
    synthesizer = AnswerSynthesizer(llm, config.llm, config.thinking)
    return DeepResearchEngine(
        config=config,
        planner=planner,
        search=search,
        fetcher=fetcher,
        extractor=extractor,
        synthesizer=synthesizer,
        llm=llm,
    )


def config_with_llm_override(config: AppConfig, llm_config: LLMConfig) -> AppConfig:
    return config.model_copy(update={"llm": llm_config}, deep=True)


def build_engine_for_model(config: AppConfig, llm_config: LLMConfig | None = None) -> DeepResearchEngine:
    effective_config = config_with_llm_override(config, llm_config) if llm_config else config
    return build_engine(effective_config)
