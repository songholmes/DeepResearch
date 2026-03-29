from deepresearch.benchmark.prompting import render_benchmark_prompt
from deepresearch.benchmark.schemas import BenchmarkRubric


def test_render_benchmark_prompt_includes_supplied_context() -> None:
    rubric = BenchmarkRubric(
        rubric_id="BR1",
        question_id="BQ1",
        must_cover_findings=["Finding A"],
    )
    rendered = render_benchmark_prompt(
        "planner_judge_user.md",
        rubric=rubric.model_dump_json(indent=2),
        plan='{"objective": "demo"}',
    )
    assert "Finding A" in rendered
    assert '"objective": "demo"' in rendered

