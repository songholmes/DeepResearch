from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..config import StageThinkingConfig
from ..llm.base import LLMMetrics
from ..schemas import ResearchPlan, ResearchReport, SearchResult, SourceDocument


class BenchmarkQuestion(BaseModel):
    question_id: str
    prompt: str
    domain: str
    difficulty: Literal["easy", "medium", "hard"]
    category: Literal["comparative", "causal", "contested", "decision"]
    rubric_id: str


class BenchmarkRubric(BaseModel):
    rubric_id: str
    question_id: str
    must_cover_findings: list[str] = Field(default_factory=list)
    known_conflicts: list[str] = Field(default_factory=list)
    required_uncertainties: list[str] = Field(default_factory=list)
    high_value_sources: list[str] = Field(default_factory=list)
    bad_patterns: list[str] = Field(default_factory=list)


class FrozenRetrievalBundle(BaseModel):
    question_id: str
    canonical_queries: list[str] = Field(default_factory=list)
    search_results: list[SearchResult] = Field(default_factory=list)
    source_documents: list[SourceDocument] = Field(default_factory=list)
    prepared_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    reference_plan: ResearchPlan | None = None


class BenchmarkTiming(BaseModel):
    wall_time_seconds: float = Field(default=0.0, ge=0.0)


class BenchmarkModelConfig(BaseModel):
    id: str
    label: str
    base_url: str
    api_key: str
    model: str
    provider: Literal["openai_compatible"] = "openai_compatible"
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2200, ge=256)
    timeout_seconds: float = Field(default=120.0, gt=0.0)
    input_cost_per_million: float = Field(default=0.0, ge=0.0)
    output_cost_per_million: float = Field(default=0.0, ge=0.0)
    endpoint_label: str | None = None
    quantization: str | None = None
    hardware_label: str | None = None


class JudgeConfig(BenchmarkModelConfig):
    enabled: bool = True


class TrackWeights(BaseModel):
    citation_faithfulness: float = 25.0
    coverage: float = 20.0
    conflict_handling: float = 15.0
    uncertainty_honesty: float = 15.0
    source_triage_quality: float = 10.0
    structured_robustness: float = 10.0
    efficiency: float = 5.0


class PlannerWeights(BaseModel):
    subquestion_coverage: float = 35.0
    query_quality: float = 30.0
    non_redundancy: float = 15.0
    validation_design: float = 20.0


class OverallWeights(BaseModel):
    frozen_retrieval: float = 0.8
    planner_quality: float = 0.2


class BenchmarkWeights(BaseModel):
    track_a: TrackWeights = Field(default_factory=TrackWeights)
    track_b: PlannerWeights = Field(default_factory=PlannerWeights)
    overall: OverallWeights = Field(default_factory=OverallWeights)


class MetricScore(BaseModel):
    name: str
    raw_score: float = Field(default=0.0, ge=0.0, le=1.0)
    points_awarded: float = Field(default=0.0, ge=0.0)
    max_points: float = Field(default=0.0, ge=0.0)
    notes: list[str] = Field(default_factory=list)


class BenchmarkRunResult(BaseModel):
    question_id: str
    model_id: str
    track: Literal["frozen_retrieval", "planner_quality"]
    status: Literal["success", "failed"] = "success"
    raw_report: dict[str, Any] | None = None
    timing: BenchmarkTiming = Field(default_factory=BenchmarkTiming)
    token_usage: LLMMetrics = Field(default_factory=LLMMetrics)
    cost_estimate: float = Field(default=0.0, ge=0.0)
    schema_failures: int = Field(default=0, ge=0)
    fallback_count: int = Field(default=0, ge=0)
    error: str | None = None


class BenchmarkScore(BaseModel):
    question_id: str
    model_id: str
    track: Literal["frozen_retrieval", "planner_quality"]
    metric_scores: dict[str, MetricScore] = Field(default_factory=dict)
    weighted_score: float = Field(default=0.0, ge=0.0)
    judge_notes: list[str] = Field(default_factory=list)
    hard_failures: list[str] = Field(default_factory=list)


class ResearchJudgeScore(BaseModel):
    citation_faithfulness: float = Field(default=0.0, ge=0.0, le=1.0)
    coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    conflict_handling: float = Field(default=0.0, ge=0.0, le=1.0)
    uncertainty_honesty: float = Field(default=0.0, ge=0.0, le=1.0)
    notes: list[str] = Field(default_factory=list)


class PlannerJudgeScore(BaseModel):
    subquestion_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    query_quality: float = Field(default=0.0, ge=0.0, le=1.0)
    validation_design: float = Field(default=0.0, ge=0.0, le=1.0)
    notes: list[str] = Field(default_factory=list)


class BenchmarkManifest(BaseModel):
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    models: list[BenchmarkModelConfig] = Field(default_factory=list)
    judge: JudgeConfig | None = None
    questions_path: str
    rubrics_path: str
    artifacts_dir: str
    runtime_thinking: StageThinkingConfig = Field(default_factory=StageThinkingConfig)


def parse_research_report(payload: dict[str, Any]) -> ResearchReport:
    return ResearchReport.model_validate(payload)


def parse_research_plan(payload: dict[str, Any]) -> ResearchPlan:
    return ResearchPlan.model_validate(payload)
