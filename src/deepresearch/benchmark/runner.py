from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Callable

from ..config import AppConfig, load_config
from ..llm.base import LLMMetrics
from ..pipeline.ranking import aggregate_search_results, combine_documents_and_assessments, normalize_url
from ..schemas import EvidenceItem, ResearchPlan, ResearchReport, SearchResult, SourceAssessment, SourceDocument
from .config import BenchmarkConfig
from .dataset import load_questions, load_rubrics, resolve_dataset_paths
from .factories import build_pipeline_components, build_reference_retrieval_components
from .io import ensure_dir, write_json
from .schemas import BenchmarkRunResult, BenchmarkTiming, FrozenRetrievalBundle


def _bundle_directories(artifacts_dir: Path) -> tuple[Path, Path, Path, Path]:
    frozen_dir = ensure_dir(artifacts_dir / "frozen")
    runs_dir = ensure_dir(artifacts_dir / "runs")
    scores_dir = ensure_dir(artifacts_dir / "scores")
    reports_dir = ensure_dir(artifacts_dir / "reports")
    return frozen_dir, runs_dir, scores_dir, reports_dir


class BenchmarkRunner:
    def __init__(
        self,
        config: BenchmarkConfig,
        progress: Callable[[str], None] | None = None,
        selected_model_ids: list[str] | None = None,
    ) -> None:
        self._config = config
        self._progress = progress
        self._selected_model_ids = selected_model_ids or []
        self._artifacts_dir = Path(config.paths.artifacts_dir)
        self._questions_path, self._rubrics_path = resolve_dataset_paths(
            questions_path=config.paths.questions_path,
            rubrics_path=config.paths.rubrics_path,
        )
        self._questions = load_questions(self._questions_path)
        self._rubrics = load_rubrics(self._rubrics_path)
        self._frozen_dir, self._runs_dir, self._scores_dir, self._reports_dir = _bundle_directories(self._artifacts_dir)

    async def prepare(self) -> None:
        base_config = load_config(self._config.prepare.reference_app_config)
        llm, planner, search, fetcher = build_reference_retrieval_components(base_config)
        self._emit(
            f"[prepare] starting with reference config={self._config.prepare.reference_app_config} "
            f"questions={len(self._questions)} top_k={self._config.prepare.top_k}"
        )
        try:
            manifest = self._config.build_manifest(str(self._questions_path), str(self._rubrics_path))
            write_json(self._artifacts_dir / "manifest.json", manifest)
            write_json(self._artifacts_dir / "questions.snapshot.json", [item.model_dump(mode="json") for item in self._questions])
            write_json(self._artifacts_dir / "rubrics.snapshot.json", [item.model_dump(mode="json") for item in self._rubrics])

            for index, question in enumerate(self._questions, start=1):
                target = self._frozen_dir / f"{question.question_id}.json"
                if target.exists() and not self._config.prepare.overwrite:
                    self._emit(f"[prepare] {index}/{len(self._questions)} {question.question_id} skipped (already frozen)")
                    continue

                self._emit(f"[prepare] {index}/{len(self._questions)} {question.question_id} planning")
                plan = await planner.create_plan(question.prompt)
                self._emit(
                    f"[prepare] {index}/{len(self._questions)} {question.question_id} searching "
                    f"queries={len(plan.search_queries)}"
                )
                search_results = await self._collect_search_results(search, plan.search_queries, base_config.search.max_results_per_query)
                candidates = aggregate_search_results(search_results, question=question.prompt, plan=plan)
                self._emit(
                    f"[prepare] {index}/{len(self._questions)} {question.question_id} fetching "
                    f"search_results={len(search_results)} candidates={min(len(candidates), self._config.prepare.top_k)}"
                )
                documents = await fetcher.fetch_many(candidates[: self._config.prepare.top_k])
                usable_documents = [item for item in documents if item.fetch_status == "ok"]
                bundle = FrozenRetrievalBundle(
                    question_id=question.question_id,
                    canonical_queries=plan.search_queries,
                    search_results=search_results,
                    source_documents=usable_documents,
                    reference_plan=plan,
                )
                write_json(target, bundle)
                self._emit(
                    f"[prepare] {index}/{len(self._questions)} {question.question_id} wrote "
                    f"{target} usable_sources={len(usable_documents)}"
                )
        finally:
            await search.close()
            await fetcher.close()
            await llm.close()
            self._emit("[prepare] complete")

    async def run(self) -> None:
        base_config = load_config(self._config.prepare.reference_app_config)
        models = self._config.resolved_models()
        if self._selected_model_ids:
            wanted = {item.lower() for item in self._selected_model_ids}
            models = [model for model in models if model.id.lower() in wanted]
        self._emit(f"[run] starting model_count={len(models)} question_count={len(self._questions)}")
        for model_index, model in enumerate(models, start=1):
            llm, planner, extractor, synthesizer = build_pipeline_components(
                base_config,
                model,
                self._config.runtime.thinking,
            )
            llm.reset_metrics()
            self._emit(f"[run] model {model_index}/{len(models)} {model.id} starting")
            try:
                model_run_dir = ensure_dir(self._runs_dir / model.id)
                for question_index, question in enumerate(self._questions, start=1):
                    self._emit(
                        f"[run] model {model.id} question {question_index}/{len(self._questions)} "
                        f"{question.question_id} planner"
                    )
                    await self._run_planner_track(question.question_id, question.prompt, model, planner, llm, model_run_dir)
                    self._emit(
                        f"[run] model {model.id} question {question_index}/{len(self._questions)} "
                        f"{question.question_id} frozen_retrieval"
                    )
                    await self._run_frozen_track(
                        question.question_id,
                        question.prompt,
                        model,
                        planner,
                        extractor,
                        synthesizer,
                        llm,
                        model_run_dir,
                    )
            finally:
                await llm.close()
                self._emit(f"[run] model {model_index}/{len(models)} {model.id} complete")
        self._emit("[run] complete")

    async def _run_planner_track(self, question_id: str, prompt: str, model, planner, llm, model_run_dir: Path) -> None:
        llm.reset_metrics()
        start = time.perf_counter()
        result = BenchmarkRunResult(question_id=question_id, model_id=model.id, track="planner_quality")
        try:
            plan = await planner.create_plan(prompt)
            result.raw_report = plan.model_dump(mode="json")
            result.status = "success"
        except Exception as exc:
            result.status = "failed"
            result.schema_failures = 1
            result.error = str(exc)
        result.timing = BenchmarkTiming(wall_time_seconds=time.perf_counter() - start)
        result.token_usage = llm.snapshot_metrics()
        result.cost_estimate = _estimate_cost(result.token_usage, model.input_cost_per_million, model.output_cost_per_million)
        write_json(model_run_dir / f"{question_id}.planner.json", result)
        self._emit(
            f"[run] planner saved model={model.id} question={question_id} status={result.status} "
            f"time={result.timing.wall_time_seconds:.2f}s cost={result.cost_estimate:.6f}"
        )

    async def _run_frozen_track(
        self,
        question_id: str,
        prompt: str,
        model,
        planner,
        extractor,
        synthesizer,
        llm,
        model_run_dir: Path,
    ) -> None:
        llm.reset_metrics()
        start = time.perf_counter()
        result = BenchmarkRunResult(question_id=question_id, model_id=model.id, track="frozen_retrieval")
        try:
            bundle = FrozenRetrievalBundle.model_validate_json((self._frozen_dir / f"{question_id}.json").read_text(encoding="utf-8"))
            report, fallback_count = await self._run_frozen_bundle(prompt, bundle, planner, extractor, synthesizer)
            result.raw_report = report.model_dump(mode="json")
            result.fallback_count = fallback_count
            result.status = "success"
        except Exception as exc:
            result.status = "failed"
            result.schema_failures = 1
            result.error = str(exc)
        result.timing = BenchmarkTiming(wall_time_seconds=time.perf_counter() - start)
        result.token_usage = llm.snapshot_metrics()
        result.cost_estimate = _estimate_cost(result.token_usage, model.input_cost_per_million, model.output_cost_per_million)
        write_json(model_run_dir / f"{question_id}.research.json", result)
        self._emit(
            f"[run] research saved model={model.id} question={question_id} status={result.status} "
            f"fallbacks={result.fallback_count} time={result.timing.wall_time_seconds:.2f}s cost={result.cost_estimate:.6f}"
        )

    async def _run_frozen_bundle(self, question: str, bundle: FrozenRetrievalBundle, planner, extractor, synthesizer) -> tuple[ResearchReport, int]:
        plan = await planner.create_plan(question)
        candidates = aggregate_search_results(bundle.search_results, question=question, plan=plan)
        source_map = {normalize_url(str(item.url)): item for item in bundle.source_documents}
        documents: list[SourceDocument] = []
        for candidate in candidates:
            document = source_map.get(normalize_url(str(candidate.url)))
            if not document:
                continue
            documents.append(
                document.model_copy(
                    update={
                        "source_id": candidate.source_id,
                        "matched_queries": candidate.matched_queries,
                        "search_positions": candidate.search_positions,
                        "initial_score": candidate.initial_score,
                        "text": document.text[: self._config.runtime.max_source_chars],
                        "content_chars": min(document.content_chars, self._config.runtime.max_source_chars),
                    }
                )
            )
        documents = documents[: self._config.runtime.max_sources]
        assessments: list[SourceAssessment] = []
        fallback_count = 0
        for document in documents:
            try:
                assessment = await extractor.extract(question=question, plan=plan, document=document)
            except Exception as exc:
                fallback_count += 1
                assessment = _fallback_assessment(document, plan, str(exc))
            assessments.append(assessment)
        ranked_sources = combine_documents_and_assessments(documents, assessments)
        synthesis = await synthesizer.synthesize(question=question, plan=plan, ranked_sources=ranked_sources)
        return ResearchReport(question=question, plan=plan, sources=ranked_sources, synthesis=synthesis), fallback_count

    async def _collect_search_results(self, search, queries: list[str], per_query_limit: int) -> list[SearchResult]:
        tasks = [search.search(query, per_query_limit) for query in queries]
        batches = await asyncio.gather(*tasks, return_exceptions=True)
        results: list[SearchResult] = []
        for batch in batches:
            if isinstance(batch, Exception):
                continue
            results.extend(batch)
        return results

    def _emit(self, message: str) -> None:
        if self._progress:
            self._progress(message)


def _fallback_assessment(document: SourceDocument, plan: ResearchPlan, error: str) -> SourceAssessment:
    evidence: list[EvidenceItem] = []
    if document.snippet:
        evidence.append(
            EvidenceItem(
                evidence_id=f"{document.source_id}-E1",
                subquestion_id=plan.subquestions[0].id,
                claim=document.snippet,
                quote=document.snippet[:240],
                reasoning="Fallback contextual evidence because model-based extraction failed.",
                support_level="contextual",
                confidence=0.35,
            )
        )
    return SourceAssessment(
        source_id=document.source_id,
        summary=document.snippet or document.text[:240],
        relevance_to_question="Fallback extraction used after a structured extraction failure.",
        usefulness_score=0.4,
        reliability_score=0.4,
        reliability_notes=[f"Fallback extraction triggered: {error}"],
        evidence=evidence,
        open_questions=["Re-run extraction for this source if it becomes decision-critical."],
    )


def _estimate_cost(metrics: LLMMetrics, input_cost_per_million: float, output_cost_per_million: float) -> float:
    return round(
        ((metrics.prompt_tokens / 1_000_000.0) * input_cost_per_million)
        + ((metrics.completion_tokens / 1_000_000.0) * output_cost_per_million),
        8,
    )
