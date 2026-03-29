from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from .io import load_models
from .schemas import BenchmarkQuestion, BenchmarkRubric


def default_questions_path() -> Path:
    return Path(str(files("deepresearch.benchmark.data").joinpath("questions.json")))


def default_rubrics_path() -> Path:
    return Path(str(files("deepresearch.benchmark.data").joinpath("rubrics.json")))


def resolve_dataset_paths(
    *,
    questions_path: str | None,
    rubrics_path: str | None,
) -> tuple[Path, Path]:
    return (
        Path(questions_path) if questions_path else default_questions_path(),
        Path(rubrics_path) if rubrics_path else default_rubrics_path(),
    )


def load_questions(path: str | Path) -> list[BenchmarkQuestion]:
    return load_models(path, BenchmarkQuestion)


def load_rubrics(path: str | Path) -> list[BenchmarkRubric]:
    return load_models(path, BenchmarkRubric)
