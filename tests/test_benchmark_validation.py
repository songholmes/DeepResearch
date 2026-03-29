from deepresearch.benchmark.schemas import BenchmarkModelConfig
from deepresearch.benchmark.validation import filter_models


def test_filter_models_selects_only_requested_ids() -> None:
    models = [
        BenchmarkModelConfig(id="gpt-5.4-mini", label="a", base_url="https://api.openai.com/v1", api_key="x", model="gpt-5.4-mini"),
        BenchmarkModelConfig(id="qwen3.5-9b", label="b", base_url="http://127.0.0.1:11434/v1", api_key="ollama", model="qwen3.5:9b"),
    ]

    filtered = filter_models(models, ["qwen3.5-9b"])

    assert len(filtered) == 1
    assert filtered[0].id == "qwen3.5-9b"
