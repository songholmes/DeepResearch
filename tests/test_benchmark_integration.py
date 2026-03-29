from __future__ import annotations

import asyncio
import json
from pathlib import Path

from deepresearch.benchmark.config import load_benchmark_config
from deepresearch.benchmark.reporting import BenchmarkReporter
from deepresearch.benchmark.runner import BenchmarkRunner
from deepresearch.benchmark.scoring import BenchmarkScorer
from deepresearch.benchmark.schemas import BenchmarkQuestion, BenchmarkRubric
from deepresearch.llm.base import LLMMetrics
from deepresearch.schemas import (
    EvidenceItem,
    ResearchPlan,
    ResearchSynthesis,
    SearchResult,
    SourceAssessment,
    SourceDocument,
    Subquestion,
    KeyFinding,
)


class FakeLLM:
    def __init__(self) -> None:
        self._metrics = LLMMetrics(requests=3, prompt_tokens=1200, completion_tokens=600, total_tokens=1800)

    def reset_metrics(self) -> None:
        self._metrics = LLMMetrics(requests=3, prompt_tokens=1200, completion_tokens=600, total_tokens=1800)

    def snapshot_metrics(self) -> LLMMetrics:
        return self._metrics.model_copy(deep=True)

    async def close(self) -> None:
        return None


class FakePlanner:
    async def create_plan(self, question: str) -> ResearchPlan:
        return ResearchPlan(
            objective=question,
            reasoning_strategy=["Compare tradeoffs"],
            knowledge_gaps=["Cost durability uncertainty"],
            subquestions=[
                Subquestion(id="SQ1", question="What are the core tradeoffs?", rationale="Decision quality", priority=5),
                Subquestion(id="SQ2", question="Where do sources disagree?", rationale="Conflict detection", priority=4),
            ],
            search_queries=[f"{question} evidence", f"{question} compare"],
            answer_checks=["Check disagreements", "Flag uncertainty"],
        )


class FakeSearch:
    async def search(self, query: str, limit: int) -> list[SearchResult]:
        return [
            SearchResult(
                query=query,
                title="Authoritative analysis",
                url="https://example.com/analysis",
                snippet="Tradeoffs, uncertainty, and costs are discussed.",
                rank=1,
                provider_score=0.8,
            ),
            SearchResult(
                query=query,
                title="Industry report",
                url="https://example.org/report",
                snippet="Benefits, risks, and disagreements are outlined.",
                rank=2,
                provider_score=0.7,
            ),
        ][:limit]

    async def close(self) -> None:
        return None


class FakeFetcher:
    async def fetch_many(self, candidates) -> list[SourceDocument]:
        docs = {
            "https://example.com/analysis": "Authoritative analysis covers cost tradeoffs, maturity, and uncertainty in deployment.",
            "https://example.org/report": "Industry report compares options, highlights disagreement, and mentions policy uncertainty.",
        }
        return [
            SourceDocument(
                **candidate.model_dump(),
                text=docs[str(candidate.url)],
                content_chars=len(docs[str(candidate.url)]),
                fetch_status="ok",
            )
            for candidate in candidates
        ]

    async def close(self) -> None:
        return None


class FakeExtractor:
    async def extract(self, *, question: str, plan: ResearchPlan, document: SourceDocument) -> SourceAssessment:
        return SourceAssessment(
            source_id=document.source_id,
            summary="Source discusses tradeoffs and uncertainty.",
            relevance_to_question="Direct",
            usefulness_score=0.85,
            reliability_score=0.8,
            reliability_notes=["Solid benchmark fixture source."],
            evidence=[
                EvidenceItem(
                    evidence_id=f"{document.source_id}-E1",
                    subquestion_id="SQ1",
                    claim="Tradeoffs are material.",
                    quote="tradeoffs",
                    reasoning="Direct support.",
                    support_level="direct",
                    confidence=0.8,
                )
            ],
            open_questions=[],
        )


class FakeSynthesizer:
    async def synthesize(self, *, question: str, plan: ResearchPlan, ranked_sources) -> ResearchSynthesis:
        return ResearchSynthesis(
            executive_summary="The answer requires tradeoff-aware analysis.",
            answer_markdown="The public evidence points to maturity and cost tradeoffs, with unresolved uncertainty [S1][S2].",
            key_findings=[
                KeyFinding(statement="Maturity and cost tradeoffs matter.", citations=["S1"], confidence=0.82),
                KeyFinding(statement="Uncertainty remains unresolved.", citations=["S2"], confidence=0.78),
            ],
            conflicts=[],
            uncertainty=[],
            follow_up_questions=[],
        )


def _write_dataset(tmp_path: Path) -> tuple[Path, Path]:
    questions = [
        BenchmarkQuestion(question_id="TQ1", prompt="Compare option A and option B for reliability.", domain="energy", difficulty="medium", category="comparative", rubric_id="TR1"),
        BenchmarkQuestion(question_id="TQ2", prompt="Why is deployment slower than expected?", domain="policy", difficulty="medium", category="causal", rubric_id="TR2"),
    ]
    rubrics = [
        BenchmarkRubric(
            rubric_id="TR1",
            question_id="TQ1",
            must_cover_findings=["tradeoffs matter", "uncertainty remains"],
            known_conflicts=[],
            required_uncertainties=[],
            high_value_sources=["analysis", "report"],
            bad_patterns=["overclaiming certainty"],
        ),
        BenchmarkRubric(
            rubric_id="TR2",
            question_id="TQ2",
            must_cover_findings=["tradeoffs matter", "uncertainty remains"],
            known_conflicts=[],
            required_uncertainties=[],
            high_value_sources=["analysis", "report"],
            bad_patterns=["overclaiming certainty"],
        ),
    ]
    questions_path = tmp_path / "questions.json"
    rubrics_path = tmp_path / "rubrics.json"
    questions_path.write_text(json.dumps([item.model_dump(mode="json") for item in questions]), encoding="utf-8")
    rubrics_path.write_text(json.dumps([item.model_dump(mode="json") for item in rubrics]), encoding="utf-8")
    return questions_path, rubrics_path


def _write_app_config(tmp_path: Path) -> Path:
    path = tmp_path / "app.toml"
    path.write_text(
        """
[llm]
provider = "openai_compatible"
base_url = "http://127.0.0.1:1234/v1"
api_key = "fake"
model = "fake"

[thinking]
planner = false
extractor = false
synthesizer = false
judge = false

[search]
provider = "tavily"
api_key = "fake"
base_url = "https://api.tavily.com/search"
        """.strip(),
        encoding="utf-8",
    )
    return path


def _write_benchmark_config(tmp_path: Path, app_config: Path, questions_path: Path, rubrics_path: Path) -> Path:
    path = tmp_path / "benchmark.toml"
    path.write_text(
        f"""
[paths]
artifacts_dir = "{(tmp_path / 'artifacts').as_posix()}"
questions_path = "{questions_path.as_posix()}"
rubrics_path = "{rubrics_path.as_posix()}"

[prepare]
reference_app_config = "{app_config.as_posix()}"
top_k = 2
overwrite = true

[runtime]
seed = 42
max_sources = 2
max_source_chars = 2000
temperature = 0.0
calibration_samples_per_model = 1

[runtime.thinking]
planner = true
extractor = false
synthesizer = false
judge = false

[[models]]
id = "model-a"
label = "Model A"
provider = "openai_compatible"
base_url = "http://127.0.0.1:1234/v1"
api_key = "fake"
model = "model-a"
temperature = 0.0
max_tokens = 1200
timeout_seconds = 30
input_cost_per_million = 0.5
output_cost_per_million = 1.0

[[models]]
id = "model-b"
label = "Model B"
provider = "openai_compatible"
base_url = "http://127.0.0.1:1234/v1"
api_key = "fake"
model = "model-b"
temperature = 0.0
max_tokens = 1200
timeout_seconds = 30
input_cost_per_million = 0.5
output_cost_per_million = 1.0

[judge]
id = "disabled-judge"
label = "Disabled Judge"
provider = "openai_compatible"
base_url = "http://127.0.0.1:1234/v1"
api_key = "fake"
model = "judge"
temperature = 0.0
max_tokens = 1000
timeout_seconds = 30
input_cost_per_million = 0.0
output_cost_per_million = 0.0
enabled = false
        """.strip(),
        encoding="utf-8",
    )
    return path


def test_benchmark_end_to_end_generates_artifacts(tmp_path: Path, monkeypatch) -> None:
    questions_path, rubrics_path = _write_dataset(tmp_path)
    app_config = _write_app_config(tmp_path)
    benchmark_config = _write_benchmark_config(tmp_path, app_config, questions_path, rubrics_path)

    def fake_reference_factory(_base_config):
        return FakeLLM(), FakePlanner(), FakeSearch(), FakeFetcher()

    def fake_pipeline_factory(_base_config, _model, _thinking=None):
        return FakeLLM(), FakePlanner(), FakeExtractor(), FakeSynthesizer()

    monkeypatch.setattr("deepresearch.benchmark.runner.build_reference_retrieval_components", fake_reference_factory)
    monkeypatch.setattr("deepresearch.benchmark.runner.build_pipeline_components", fake_pipeline_factory)

    config = load_benchmark_config(benchmark_config)
    runner = BenchmarkRunner(config)
    asyncio.run(runner.prepare())
    asyncio.run(runner.run())
    asyncio.run(BenchmarkScorer(config).score())
    BenchmarkReporter(config).report()

    artifacts_dir = tmp_path / "artifacts"
    assert (artifacts_dir / "frozen" / "TQ1.json").exists()
    assert (artifacts_dir / "runs" / "model-a" / "TQ1.research.json").exists()
    assert (artifacts_dir / "scores" / "research_scores.json").exists()
    assert (artifacts_dir / "reports" / "leaderboard.json").exists()
    assert (artifacts_dir / "reports" / "per_question_scores.csv").exists()

    before = (artifacts_dir / "reports" / "leaderboard.json").read_text(encoding="utf-8")
    asyncio.run(BenchmarkScorer(config).score())
    BenchmarkReporter(config).report()
    after = (artifacts_dir / "reports" / "leaderboard.json").read_text(encoding="utf-8")
    assert before == after


def test_benchmark_single_model_score_and_report_do_not_overwrite_global_outputs(tmp_path: Path, monkeypatch) -> None:
    questions_path, rubrics_path = _write_dataset(tmp_path)
    app_config = _write_app_config(tmp_path)
    benchmark_config = _write_benchmark_config(tmp_path, app_config, questions_path, rubrics_path)

    def fake_reference_factory(_base_config):
        return FakeLLM(), FakePlanner(), FakeSearch(), FakeFetcher()

    def fake_pipeline_factory(_base_config, _model, _thinking=None):
        return FakeLLM(), FakePlanner(), FakeExtractor(), FakeSynthesizer()

    monkeypatch.setattr("deepresearch.benchmark.runner.build_reference_retrieval_components", fake_reference_factory)
    monkeypatch.setattr("deepresearch.benchmark.runner.build_pipeline_components", fake_pipeline_factory)

    config = load_benchmark_config(benchmark_config)
    runner = BenchmarkRunner(config)
    asyncio.run(runner.prepare())
    asyncio.run(runner.run())
    asyncio.run(BenchmarkScorer(config).score())
    BenchmarkReporter(config).report()

    artifacts_dir = tmp_path / "artifacts"
    global_leaderboard_before = (artifacts_dir / "reports" / "leaderboard.json").read_text(encoding="utf-8")

    asyncio.run(BenchmarkScorer(config, selected_model_ids=["model-a"]).score())
    BenchmarkReporter(config, selected_model_ids=["model-a"]).report()

    planner_scores = json.loads((artifacts_dir / "scores" / "planner_scores.json").read_text(encoding="utf-8"))
    research_scores = json.loads((artifacts_dir / "scores" / "research_scores.json").read_text(encoding="utf-8"))

    assert {item["model_id"] for item in planner_scores} == {"model-a", "model-b"}
    assert {item["model_id"] for item in research_scores} == {"model-a", "model-b"}
    assert (artifacts_dir / "reports" / "leaderboard.model-a.json").exists()
    assert (artifacts_dir / "reports" / "per_question_scores.model-a.csv").exists()
    assert (artifacts_dir / "reports" / "model_summary.model-a.md").exists()
    assert (artifacts_dir / "reports" / "leaderboard.json").read_text(encoding="utf-8") == global_leaderboard_before
