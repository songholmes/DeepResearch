from __future__ import annotations

from pathlib import Path


PROMPT_DIR = Path(__file__).resolve().parent / "prompts"


class _SafeFormatDict(dict[str, object]):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def render_benchmark_prompt(name: str, **kwargs: object) -> str:
    template = (PROMPT_DIR / name).read_text(encoding="utf-8")
    return template.format_map(_SafeFormatDict(**kwargs))
