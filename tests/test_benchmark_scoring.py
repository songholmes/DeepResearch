from deepresearch.benchmark.scoring import estimate_cost


def test_estimate_cost_uses_prompt_and_completion_rates() -> None:
    value = estimate_cost(1000, 500, 0.75, 4.5)
    assert value == 0.003

