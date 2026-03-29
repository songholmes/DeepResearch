from __future__ import annotations

import json
import math
import random
import re
from collections import defaultdict
from pathlib import Path
from typing import Callable

from ..config import LLMConfig
from ..llm.openai_compatible import OpenAICompatibleLLM
from ..schemas import ResearchPlan, ResearchReport
from .config import BenchmarkConfig
from .dataset import load_questions, load_rubrics, resolve_dataset_paths
from .io import ensure_dir, read_json, write_json, write_jsonl
from .prompting import render_benchmark_prompt
from .schemas import (
    BenchmarkQuestion,
    BenchmarkRubric,
    BenchmarkRunResult,
    BenchmarkScore,
    JudgeConfig,
    MetricScore,
    PlannerJudgeScore,
    ResearchJudgeScore,
    parse_research_plan,
    parse_research_report,
)


_CITATION_RE = re.compile(r"\[(S\d+)\]")
_WORD_RE = re.compile(r"[a-z0-9]{3,}")


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall(_normalize(text)))


def _text_match_ratio(answer_text: str, target: str) -> float:
    answer_tokens = _tokens(answer_text)
    target_tokens = _tokens(target)
    if not target_tokens:
        return 1.0
    overlap = len(answer_tokens & target_tokens)
    return overlap / max(1, len(target_tokens))


def _contains_validation_terms(values: list[str]) -> float:
    joined = " ".join(values).lower()
    score = 0.0
    for term in ("conflict", "disagreement", "uncertainty", "verify", "evidence", "counter", "validate"):
        if term in joined:
            score += 1.0
    return min(score / 4.0, 1.0)


def _pairwise_similarity(values: list[str]) -> float:
    if len(values) <= 1:
        return 0.0
    pairs = 0
    total = 0.0
    tokenized = [_tokens(value) for value in values]
    for index, left in enumerate(tokenized):
        for right in tokenized[index + 1 :]:
            pairs += 1
            union = left | right
            if not union:
                continue
            total += len(left & right) / len(union)
    return total / max(1, pairs)


def estimate_cost(prompt_tokens: int, completion_tokens: int, input_cost_per_million: float, output_cost_per_million: float) -> float:
    return round((prompt_tokens / 1_000_000.0) * input_cost_per_million + (completion_tokens / 1_000_000.0) * output_cost_per_million, 8)


class BenchmarkScorer:
    def __init__(
        self,
        config: BenchmarkConfig,
        progress: Callable[[str], None] | None = None,
        selected_model_ids: list[str] | None = None,
    ) -> None:
        self._config = config
        self._progress = progress
        self._selected_model_ids = {item.lower() for item in (selected_model_ids or [])}
        self._artifacts_dir = Path(config.paths.artifacts_dir)
        self._runs_dir = self._artifacts_dir / "runs"
        self._scores_dir = ensure_dir(self._artifacts_dir / "scores")
        self._reports_dir = ensure_dir(self._artifacts_dir / "reports")
        questions_path, rubrics_path = resolve_dataset_paths(
            questions_path=config.paths.questions_path,
            rubrics_path=config.paths.rubrics_path,
        )
        self._questions = {item.question_id: item for item in load_questions(questions_path)}
        self._rubrics = {item.question_id: item for item in load_rubrics(rubrics_path)}

    async def score(self) -> None:
        judge = self._build_judge()
        self._emit(
            f"[score] starting questions={len(self._questions)} judge_enabled={'yes' if judge else 'no'} "
            f"artifacts={self._artifacts_dir}"
        )
        try:
            planner_runs, research_runs = self._load_runs()
            efficiency_lookup = self._build_efficiency_lookup(research_runs)
            planner_scores: list[BenchmarkScore] = []
            research_scores: list[BenchmarkScore] = []
            audit_rows: list[dict] = []

            for index, run in enumerate(planner_runs, start=1):
                self._emit(
                    f"[score] planner {index}/{len(planner_runs)} model={run.model_id} question={run.question_id}"
                )
                score = await self._score_planner_run(run, judge)
                planner_scores.append(score)
            for index, run in enumerate(research_runs, start=1):
                self._emit(
                    f"[score] research {index}/{len(research_runs)} model={run.model_id} question={run.question_id}"
                )
                score = await self._score_research_run(run, judge, efficiency_lookup)
                research_scores.append(score)
                audit_rows.append(self._build_audit_row(run, score))

            merged_planner_scores = self._merge_score_file(self._scores_dir / "planner_scores.json", planner_scores)
            merged_research_scores = self._merge_score_file(self._scores_dir / "research_scores.json", research_scores)
            write_json(self._scores_dir / "planner_scores.json", [item.model_dump(mode="json") for item in merged_planner_scores])
            write_json(self._scores_dir / "research_scores.json", [item.model_dump(mode="json") for item in merged_research_scores])
            merged_audit_rows = self._merge_audit_rows(self._reports_dir / "judge_audit_sample.jsonl", audit_rows)
            write_jsonl(self._reports_dir / "judge_audit_sample.jsonl", self._sample_audit_rows(merged_audit_rows))
            self._emit(
                f"[score] wrote planner_scores={len(planner_scores)} research_scores={len(research_scores)} "
                f"merged_planner_scores={len(merged_planner_scores)} merged_research_scores={len(merged_research_scores)}"
            )
        finally:
            if judge:
                await judge.close()
            self._emit("[score] complete")

    def _load_runs(self) -> tuple[list[BenchmarkRunResult], list[BenchmarkRunResult]]:
        planner_runs: list[BenchmarkRunResult] = []
        research_runs: list[BenchmarkRunResult] = []
        for model_dir in self._runs_dir.iterdir():
            if not model_dir.is_dir():
                continue
            if self._selected_model_ids and model_dir.name.lower() not in self._selected_model_ids:
                continue
            for path in model_dir.glob("*.json"):
                run = BenchmarkRunResult.model_validate(read_json(path))
                if run.track == "planner_quality":
                    planner_runs.append(run)
                else:
                    research_runs.append(run)
        planner_runs.sort(key=lambda item: (item.model_id, item.question_id))
        research_runs.sort(key=lambda item: (item.model_id, item.question_id))
        return planner_runs, research_runs

    def _build_efficiency_lookup(self, runs: list[BenchmarkRunResult]) -> dict[tuple[str, str], float]:
        by_question: dict[str, list[BenchmarkRunResult]] = defaultdict(list)
        for run in runs:
            by_question[run.question_id].append(run)
        lookup: dict[tuple[str, str], float] = {}
        for question_id, items in by_question.items():
            costs = [item.cost_estimate for item in items if item.cost_estimate > 0] or [0.0]
            times = [item.timing.wall_time_seconds for item in items if item.timing.wall_time_seconds > 0] or [1.0]
            min_cost = min(costs)
            max_cost = max(costs)
            min_time = min(times)
            max_time = max(times)
            for item in items:
                cost_component = _normalize_inverse(item.cost_estimate, min_cost, max_cost)
                time_component = _normalize_inverse(item.timing.wall_time_seconds, min_time, max_time)
                lookup[(question_id, item.model_id)] = round((cost_component + time_component) / 2.0, 4)
        return lookup

    async def _score_planner_run(self, run: BenchmarkRunResult, judge) -> BenchmarkScore:
        rubric = self._rubrics[run.question_id]
        score = BenchmarkScore(question_id=run.question_id, model_id=run.model_id, track=run.track)
        weights = self._config.weights.track_b
        if run.status != "success" or not run.raw_report:
            score.hard_failures.append(run.error or "Planner run failed.")
            score.metric_scores = {
                "subquestion_coverage": MetricScore(name="subquestion_coverage", max_points=weights.subquestion_coverage),
                "query_quality": MetricScore(name="query_quality", max_points=weights.query_quality),
                "non_redundancy": MetricScore(name="non_redundancy", max_points=weights.non_redundancy),
                "validation_design": MetricScore(name="validation_design", max_points=weights.validation_design),
            }
            return score

        plan = parse_research_plan(run.raw_report)
        judge_score: PlannerJudgeScore | None = None
        if judge:
            judge_score = await self._judge_planner(plan, rubric, judge)
            score.judge_notes.extend(judge_score.notes)
        non_redundancy_raw = max(0.0, 1.0 - _pairwise_similarity([item.question for item in plan.subquestions]))
        validation_det = _contains_validation_terms(plan.answer_checks)
        coverage_det = _heuristic_plan_coverage(plan, rubric)
        query_det = _heuristic_query_quality(plan.search_queries)

        subquestion_raw = _blend(coverage_det, judge_score.subquestion_coverage if judge_score else coverage_det, judge_weight=0.75)
        query_raw = _blend(query_det, judge_score.query_quality if judge_score else query_det, judge_weight=0.75)
        validation_raw = _blend(validation_det, judge_score.validation_design if judge_score else validation_det, judge_weight=0.7)

        score.metric_scores = {
            "subquestion_coverage": _metric("subquestion_coverage", subquestion_raw, weights.subquestion_coverage),
            "query_quality": _metric("query_quality", query_raw, weights.query_quality),
            "non_redundancy": _metric("non_redundancy", non_redundancy_raw, weights.non_redundancy),
            "validation_design": _metric("validation_design", validation_raw, weights.validation_design),
        }
        score.weighted_score = round(sum(item.points_awarded for item in score.metric_scores.values()), 4)
        return score

    async def _score_research_run(self, run: BenchmarkRunResult, judge, efficiency_lookup: dict[tuple[str, str], float]) -> BenchmarkScore:
        rubric = self._rubrics[run.question_id]
        bundle = read_json(self._artifacts_dir / "frozen" / f"{run.question_id}.json")
        score = BenchmarkScore(question_id=run.question_id, model_id=run.model_id, track=run.track)
        weights = self._config.weights.track_a
        if run.status != "success" or not run.raw_report:
            score.hard_failures.append(run.error or "Research run failed.")
            score.metric_scores = {
                "citation_faithfulness": MetricScore(name="citation_faithfulness", max_points=weights.citation_faithfulness),
                "coverage": MetricScore(name="coverage", max_points=weights.coverage),
                "conflict_handling": MetricScore(name="conflict_handling", max_points=weights.conflict_handling),
                "uncertainty_honesty": MetricScore(name="uncertainty_honesty", max_points=weights.uncertainty_honesty),
                "source_triage_quality": MetricScore(name="source_triage_quality", max_points=weights.source_triage_quality),
                "structured_robustness": MetricScore(name="structured_robustness", max_points=weights.structured_robustness),
                "efficiency": MetricScore(name="efficiency", max_points=weights.efficiency),
            }
            return score

        report = parse_research_report(run.raw_report)
        judge_score: ResearchJudgeScore | None = None
        if judge:
            judge_score = await self._judge_research(report, rubric, bundle, judge)
            score.judge_notes.extend(judge_score.notes)

        citation_det = _deterministic_citation_faithfulness(report, bundle)
        coverage_det = _heuristic_research_coverage(report, rubric)
        conflict_det = _heuristic_conflict_handling(report, rubric)
        uncertainty_det = _heuristic_uncertainty(report, rubric)
        triage_det = _source_triage_quality(report, rubric)
        structured_det, hard_failures = _structured_robustness(run, report, rubric)
        score.hard_failures.extend(hard_failures)
        efficiency_det = efficiency_lookup.get((run.question_id, run.model_id), 0.5)

        score.metric_scores = {
            "citation_faithfulness": _metric(
                "citation_faithfulness",
                _blend(citation_det, judge_score.citation_faithfulness if judge_score else citation_det, judge_weight=0.4),
                weights.citation_faithfulness,
            ),
            "coverage": _metric(
                "coverage",
                _blend(coverage_det, judge_score.coverage if judge_score else coverage_det, judge_weight=0.75),
                weights.coverage,
            ),
            "conflict_handling": _metric(
                "conflict_handling",
                _blend(conflict_det, judge_score.conflict_handling if judge_score else conflict_det, judge_weight=0.7),
                weights.conflict_handling,
            ),
            "uncertainty_honesty": _metric(
                "uncertainty_honesty",
                _blend(uncertainty_det, judge_score.uncertainty_honesty if judge_score else uncertainty_det, judge_weight=0.7),
                weights.uncertainty_honesty,
            ),
            "source_triage_quality": _metric("source_triage_quality", triage_det, weights.source_triage_quality),
            "structured_robustness": _metric("structured_robustness", structured_det, weights.structured_robustness),
            "efficiency": _metric("efficiency", efficiency_det, weights.efficiency),
        }
        score.weighted_score = round(sum(item.points_awarded for item in score.metric_scores.values()), 4)
        return score

    def _build_judge(self) -> OpenAICompatibleLLM | None:
        judge_config = self._config.resolved_judge()
        if not judge_config or not judge_config.enabled:
            return None
        return OpenAICompatibleLLM(
            LLMConfig(
                provider=judge_config.provider,
                model=judge_config.model,
                base_url=judge_config.base_url,
                api_key=judge_config.api_key,
                endpoint_label=judge_config.endpoint_label,
                temperature=judge_config.temperature,
                max_tokens=judge_config.max_tokens,
                timeout_seconds=judge_config.timeout_seconds,
            )
        )

    def _emit(self, message: str) -> None:
        if self._progress:
            self._progress(message)

    async def _judge_research(self, report: ResearchReport, rubric: BenchmarkRubric, bundle: dict, judge: OpenAICompatibleLLM) -> ResearchJudgeScore:
        cited_sources = []
        source_map = {item["source_id"]: item for item in bundle["source_documents"]}
        for citation in sorted(_all_citations(report)):
            source = source_map.get(citation)
            if source:
                cited_sources.append(
                    {
                        "source_id": citation,
                        "title": source["title"],
                        "url": source["url"],
                        "excerpt": source["text"][:1200],
                    }
                )
        return await judge.generate_structured(
            schema=ResearchJudgeScore,
            system_prompt=render_benchmark_prompt("research_judge_system.md"),
            user_prompt=render_benchmark_prompt(
                "research_judge_user.md",
                question=report.question,
                rubric=BenchmarkRubric.model_validate(rubric).model_dump_json(indent=2),
                answer=report.synthesis.answer_markdown,
                key_findings="\n".join(f"- {item.statement}" for item in report.synthesis.key_findings),
                conflicts="\n".join(f"- {item.topic}: {item.description}" for item in report.synthesis.conflicts),
                uncertainty="\n".join(f"- {item.issue}: {item.impact}" for item in report.synthesis.uncertainty),
                sources="\n".join(f"- [{item.source_id}] {item.title}: {item.summary}" for item in report.sources),
                cited_source_excerpts="\n".join(
                    f"- [{item['source_id']}] {item['title']} ({item['url']}): {item['excerpt']}" for item in cited_sources
                ),
            ),
            temperature=0.0,
            max_tokens=min(1800, judge._config.max_tokens),
            think=self._config.runtime.thinking.judge,
        )

    async def _judge_planner(self, plan: ResearchPlan, rubric: BenchmarkRubric, judge: OpenAICompatibleLLM) -> PlannerJudgeScore:
        return await judge.generate_structured(
            schema=PlannerJudgeScore,
            system_prompt=render_benchmark_prompt("planner_judge_system.md"),
            user_prompt=render_benchmark_prompt(
                "planner_judge_user.md",
                rubric=BenchmarkRubric.model_validate(rubric).model_dump_json(indent=2),
                plan=plan.model_dump_json(indent=2),
            ),
            temperature=0.0,
            max_tokens=min(1400, judge._config.max_tokens),
            think=self._config.runtime.thinking.judge,
        )

    def _build_audit_row(self, run: BenchmarkRunResult, score: BenchmarkScore) -> dict:
        return {
            "question_id": run.question_id,
            "model_id": run.model_id,
            "track": run.track,
            "weighted_score": score.weighted_score,
            "judge_notes": score.judge_notes,
            "hard_failures": score.hard_failures,
            "raw_report": run.raw_report,
        }

    def _sample_audit_rows(self, rows: list[dict]) -> list[dict]:
        rng = random.Random(self._config.runtime.seed)
        by_model: dict[str, list[dict]] = defaultdict(list)
        for row in rows:
            if row["track"] == "frozen_retrieval":
                by_model[row["model_id"]].append(row)
        sampled: list[dict] = []
        for model_id, values in by_model.items():
            take = min(self._config.runtime.calibration_samples_per_model, len(values))
            sampled.extend(rng.sample(values, take))
        return sampled

    def _merge_score_file(self, path: Path, new_scores: list[BenchmarkScore]) -> list[BenchmarkScore]:
        if not path.exists() or not self._selected_model_ids:
            return new_scores
        existing = [BenchmarkScore.model_validate(item) for item in read_json(path)]
        new_keys = {(item.model_id.lower(), item.question_id, item.track) for item in new_scores}
        preserved = [
            item for item in existing
            if (item.model_id.lower(), item.question_id, item.track) not in new_keys
        ]
        merged = preserved + new_scores
        merged.sort(key=lambda item: (item.model_id, item.question_id, item.track))
        return merged

    def _merge_audit_rows(self, path: Path, new_rows: list[dict]) -> list[dict]:
        if not path.exists() or not self._selected_model_ids:
            return new_rows
        existing_rows: list[dict] = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    existing_rows.append(json.loads(line))
        new_keys = {(row["model_id"].lower(), row["question_id"], row["track"]) for row in new_rows}
        preserved = [
            row for row in existing_rows
            if (row["model_id"].lower(), row["question_id"], row["track"]) not in new_keys
        ]
        merged = preserved + new_rows
        merged.sort(key=lambda item: (item["model_id"], item["question_id"], item["track"]))
        return merged


def _normalize_inverse(value: float, minimum: float, maximum: float) -> float:
    if maximum <= minimum:
        return 1.0
    return max(0.0, min(1.0, 1.0 - ((value - minimum) / (maximum - minimum))))


def _blend(deterministic: float, judged: float, *, judge_weight: float) -> float:
    return round(((1.0 - judge_weight) * deterministic) + (judge_weight * judged), 4)


def _metric(name: str, raw: float, max_points: float) -> MetricScore:
    raw = max(0.0, min(1.0, raw))
    return MetricScore(name=name, raw_score=raw, max_points=max_points, points_awarded=round(raw * max_points, 4))


def _all_citations(report: ResearchReport) -> set[str]:
    citations = set(_CITATION_RE.findall(report.synthesis.answer_markdown))
    for item in report.synthesis.key_findings:
        citations.update(item.citations)
    for item in report.synthesis.conflicts:
        citations.update(item.citations)
    for item in report.synthesis.uncertainty:
        citations.update(item.citations)
    return citations


def _deterministic_citation_faithfulness(report: ResearchReport, bundle: dict) -> float:
    citations = _all_citations(report)
    if not citations:
        return 0.0
    valid_source_ids = {item.source_id for item in report.sources}
    valid_ratio = len(citations & valid_source_ids) / len(citations)
    bundle_map = {item["source_id"]: item for item in bundle["source_documents"]}
    grounded_quotes = 0
    total_quotes = 0
    for source in report.sources:
        bundle_source = bundle_map.get(source.source_id)
        if not bundle_source:
            continue
        text = bundle_source["text"]
        for evidence in source.evidence:
            total_quotes += 1
            if evidence.quote and evidence.quote in text:
                grounded_quotes += 1
    quote_ratio = grounded_quotes / max(1, total_quotes)
    return round((0.6 * valid_ratio) + (0.4 * quote_ratio), 4)


def _heuristic_research_coverage(report: ResearchReport, rubric: BenchmarkRubric) -> float:
    haystack = " ".join(
        [report.synthesis.answer_markdown]
        + [item.statement for item in report.synthesis.key_findings]
        + [source.summary for source in report.sources]
    )
    matches = [_text_match_ratio(haystack, finding) >= 0.35 for finding in rubric.must_cover_findings]
    return sum(matches) / max(1, len(rubric.must_cover_findings))


def _heuristic_conflict_handling(report: ResearchReport, rubric: BenchmarkRubric) -> float:
    if not rubric.known_conflicts:
        return 1.0 if not report.synthesis.conflicts or len(report.synthesis.conflicts) <= 2 else 0.8
    haystack = " ".join([item.description for item in report.synthesis.conflicts] + [report.synthesis.answer_markdown])
    matches = [_text_match_ratio(haystack, finding) >= 0.3 for finding in rubric.known_conflicts]
    citation_bonus = 1.0 if all(item.citations for item in report.synthesis.conflicts) else 0.75
    return min(1.0, (sum(matches) / max(1, len(matches))) * citation_bonus)


def _heuristic_uncertainty(report: ResearchReport, rubric: BenchmarkRubric) -> float:
    if not rubric.required_uncertainties:
        return 1.0 if not report.synthesis.uncertainty or len(report.synthesis.uncertainty) <= 2 else 0.8
    haystack = " ".join([item.issue + " " + item.impact for item in report.synthesis.uncertainty] + [report.synthesis.answer_markdown])
    matches = [_text_match_ratio(haystack, finding) >= 0.3 for finding in rubric.required_uncertainties]
    return sum(matches) / max(1, len(matches))


def _source_triage_quality(report: ResearchReport, rubric: BenchmarkRubric) -> float:
    if not rubric.high_value_sources:
        return 0.5
    gains: list[float] = []
    for index, source in enumerate(report.sources, start=1):
        haystack = f"{source.source_id} {source.title} {source.url} {source.domain}".lower()
        gain = 1.0 if any(hint.lower() in haystack for hint in rubric.high_value_sources) else 0.0
        gains.append(gain / math.log2(index + 1))
    dcg = sum(gains)
    ideal_hits = min(len(rubric.high_value_sources), len(report.sources))
    if ideal_hits == 0:
        return 0.0
    idcg = sum(1.0 / math.log2(index + 1) for index in range(1, ideal_hits + 1))
    return min(1.0, dcg / max(idcg, 1e-6))


def _structured_robustness(run: BenchmarkRunResult, report: ResearchReport, rubric: BenchmarkRubric) -> tuple[float, list[str]]:
    hard_failures: list[str] = []
    citations = _all_citations(report)
    valid_source_ids = {item.source_id for item in report.sources}
    invalid_citations = sorted(citation for citation in citations if citation not in valid_source_ids)
    if invalid_citations:
        hard_failures.append(f"Invalid citations: {', '.join(invalid_citations)}")
    high_confidence_uncited = [
        item.statement
        for item in report.synthesis.key_findings
        if item.confidence >= 0.75 and not item.citations
    ]
    if high_confidence_uncited:
        hard_failures.append("High-confidence findings without citations.")
    if rubric.required_uncertainties and not report.synthesis.uncertainty:
        hard_failures.append("Required uncertainty section missing.")

    schema_component = 0.0 if run.schema_failures else 1.0
    fallback_component = max(0.0, 1.0 - min(run.fallback_count / max(1, len(report.sources)), 1.0))
    citation_component = 1.0 if not invalid_citations else max(0.0, 1.0 - (len(invalid_citations) / max(1, len(citations))))
    confidence_component = 0.0 if high_confidence_uncited else 1.0
    uncertainty_component = 0.0 if ("Required uncertainty section missing." in hard_failures) else 1.0
    raw = (schema_component + fallback_component + citation_component + confidence_component + uncertainty_component) / 5.0
    return round(raw, 4), hard_failures


def _heuristic_plan_coverage(plan: ResearchPlan, rubric: BenchmarkRubric) -> float:
    haystack = " ".join([item.question for item in plan.subquestions] + plan.reasoning_strategy + plan.knowledge_gaps)
    matches = [_text_match_ratio(haystack, finding) >= 0.25 for finding in rubric.must_cover_findings]
    return sum(matches) / max(1, len(matches))


def _heuristic_query_quality(queries: list[str]) -> float:
    if not queries:
        return 0.0
    lengths = []
    specificity = 0.0
    for query in queries:
        tokens = _tokens(query)
        lengths.append(len(tokens))
        if any(char.isdigit() for char in query) or any(term in query.lower() for term in ("policy", "cost", "evidence", "compare", "vs", "impact", "risk")):
            specificity += 1.0
    diversity = max(0.0, 1.0 - _pairwise_similarity(queries))
    length_score = sum(min(length / 6.0, 1.0) for length in lengths) / len(lengths)
    specificity_score = specificity / len(queries)
    return round((0.4 * diversity) + (0.3 * length_score) + (0.3 * specificity_score), 4)
