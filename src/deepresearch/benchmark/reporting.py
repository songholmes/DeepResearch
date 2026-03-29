from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Callable

from .config import BenchmarkConfig
from .io import ensure_dir, read_json
from .schemas import BenchmarkRunResult, BenchmarkScore


class BenchmarkReporter:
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
        self._scores_dir = self._artifacts_dir / "scores"
        self._reports_dir = ensure_dir(self._artifacts_dir / "reports")

    def report(self) -> None:
        self._emit(f"[report] loading scores from {self._scores_dir}")
        planner_scores = [BenchmarkScore.model_validate(item) for item in read_json(self._scores_dir / "planner_scores.json")]
        research_scores = [BenchmarkScore.model_validate(item) for item in read_json(self._scores_dir / "research_scores.json")]
        if self._selected_model_ids:
            planner_scores = [item for item in planner_scores if item.model_id.lower() in self._selected_model_ids]
            research_scores = [item for item in research_scores if item.model_id.lower() in self._selected_model_ids]
        run_stats = self._load_run_stats()
        per_model = self._aggregate(planner_scores, research_scores, run_stats)
        suffix = self._output_suffix()
        self._write_leaderboards(per_model, suffix=suffix)
        self._write_per_question_scores(planner_scores, research_scores, suffix=suffix)
        self._emit(
            f"[report] complete models={len(per_model)} leaderboard={self._reports_dir / self._filename('leaderboard.csv', suffix)} "
            f"summary={self._reports_dir / self._filename('model_summary.md', suffix)}"
        )

    def _aggregate(
        self,
        planner_scores: list[BenchmarkScore],
        research_scores: list[BenchmarkScore],
        run_stats: dict[str, dict[str, float]],
    ) -> list[dict]:
        planner_by_model = _mean_scores(planner_scores)
        research_by_model = _mean_scores(research_scores)
        rows: list[dict] = []
        models = self._config.models
        if self._selected_model_ids:
            models = [model for model in models if model.id.lower() in self._selected_model_ids]
        for model in models:
            planner = planner_by_model.get(model.id, {})
            research = research_by_model.get(model.id, {})
            stats = run_stats.get(model.id, {})
            overall = (
                self._config.weights.overall.frozen_retrieval * research.get("weighted_score", 0.0)
                + self._config.weights.overall.planner_quality * planner.get("weighted_score", 0.0)
            )
            avg_cost = stats.get("avg_cost", 0.0)
            avg_latency = stats.get("avg_latency_seconds", 0.0)
            cost_per_point = avg_cost / overall if overall > 0 else 0.0
            rows.append(
                {
                    "model_id": model.id,
                    "label": model.label,
                    "overall_score": round(overall, 4),
                    "frozen_retrieval_score": research.get("weighted_score", 0.0),
                    "planner_score": planner.get("weighted_score", 0.0),
                    "quality_only_score": round(
                        research.get("citation_faithfulness", 0.0)
                        + research.get("coverage", 0.0)
                        + research.get("conflict_handling", 0.0)
                        + research.get("uncertainty_honesty", 0.0),
                        4,
                    ),
                    "faithfulness_score": research.get("citation_faithfulness", 0.0),
                    "avg_latency_seconds": avg_latency,
                    "avg_cost": avg_cost,
                    "cost_per_point": round(cost_per_point, 8),
                }
            )
        rows.sort(key=lambda item: item["overall_score"], reverse=True)
        return rows

    def _write_leaderboards(self, rows: list[dict], *, suffix: str) -> None:
        json_path = self._reports_dir / self._filename("leaderboard.json", suffix)
        json_path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

        csv_path = self._reports_dir / self._filename("leaderboard.csv", suffix)
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else ["model_id"])
            writer.writeheader()
            writer.writerows(rows)

        lines = [
            "# Benchmark Summary",
            "",
            "| Model | Overall | Frozen Retrieval | Planner | Faithfulness | Avg Latency (s) | Avg Cost |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for row in rows:
            lines.append(
                f"| {row['label']} | {row['overall_score']:.2f} | {row['frozen_retrieval_score']:.2f} | "
                f"{row['planner_score']:.2f} | {row['faithfulness_score']:.2f} | {row['avg_latency_seconds']:.2f} | {row['avg_cost']:.6f} |"
            )
        (self._reports_dir / self._filename("model_summary.md", suffix)).write_text("\n".join(lines), encoding="utf-8")

    def _write_per_question_scores(self, planner_scores: list[BenchmarkScore], research_scores: list[BenchmarkScore], *, suffix: str) -> None:
        rows = []
        for score in planner_scores + research_scores:
            row = {
                "question_id": score.question_id,
                "model_id": score.model_id,
                "track": score.track,
                "weighted_score": score.weighted_score,
                "hard_failures": "; ".join(score.hard_failures),
                "judge_notes": "; ".join(score.judge_notes),
            }
            for name, metric in score.metric_scores.items():
                row[f"metric_{name}"] = metric.points_awarded
                row[f"raw_{name}"] = metric.raw_score
            rows.append(row)

        csv_path = self._reports_dir / self._filename("per_question_scores.csv", suffix)
        all_keys = sorted({key for row in rows for key in row.keys()})
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=all_keys)
            writer.writeheader()
            writer.writerows(rows)

    def _load_run_stats(self) -> dict[str, dict[str, float]]:
        stats: dict[str, dict[str, float]] = {}
        runs_dir = self._artifacts_dir / "runs"
        for model_dir in runs_dir.iterdir():
            if not model_dir.is_dir():
                continue
            if self._selected_model_ids and model_dir.name.lower() not in self._selected_model_ids:
                continue
            runs = [BenchmarkRunResult.model_validate(read_json(path)) for path in model_dir.glob("*.research.json")]
            if not runs:
                continue
            stats[model_dir.name] = {
                "avg_latency_seconds": round(sum(run.timing.wall_time_seconds for run in runs) / len(runs), 4),
                "avg_cost": round(sum(run.cost_estimate for run in runs) / len(runs), 8),
            }
        return stats

    def _emit(self, message: str) -> None:
        if self._progress:
            self._progress(message)

    def _output_suffix(self) -> str:
        if not self._selected_model_ids:
            return ""
        selected = sorted(self._selected_model_ids)
        return "." + ".".join(item.replace(":", "-") for item in selected)

    def _filename(self, base_name: str, suffix: str) -> str:
        if not suffix:
            return base_name
        stem, dot, ext = base_name.partition(".")
        return f"{stem}{suffix}.{ext}" if dot else f"{base_name}{suffix}"


def _mean_scores(scores: list[BenchmarkScore]) -> dict[str, dict]:
    grouped: dict[str, list[BenchmarkScore]] = defaultdict(list)
    for score in scores:
        grouped[score.model_id].append(score)

    results: dict[str, dict] = {}
    for model_id, model_scores in grouped.items():
        metric_totals: dict[str, float] = defaultdict(float)
        for score in model_scores:
            metric_totals["weighted_score"] += score.weighted_score
            for name, metric in score.metric_scores.items():
                metric_totals[name] += metric.points_awarded
        count = len(model_scores)
        results[model_id] = {name: round(total / count, 4) for name, total in metric_totals.items()}
    return results
