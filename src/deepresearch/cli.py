from __future__ import annotations

import asyncio
import json
from pathlib import Path

import typer
import uvicorn

from .api import create_app
from .benchmark.config import load_benchmark_config
from .benchmark.reporting import BenchmarkReporter
from .benchmark.runner import BenchmarkRunner
from .benchmark.scoring import BenchmarkScorer
from .benchmark.validation import validate_benchmark_config
from .config import load_config
from .factories import build_engine
from .render import render_report_markdown


app = typer.Typer(help="Deep Research CLI")
benchmark_app = typer.Typer(help="Benchmark commands")
app.add_typer(benchmark_app, name="benchmark")


def _benchmark_progress(message: str) -> None:
    typer.echo(message, err=True)


@app.command()
def research(
    question: str = typer.Argument(..., help="Question to research."),
    config: Path = typer.Option(..., "--config", "-c", exists=True, readable=True),
    json_output: bool = typer.Option(False, "--json", help="Print raw JSON instead of Markdown."),
    output: Path | None = typer.Option(None, "--output", "-o", help="Optional output file."),
) -> None:
    asyncio.run(_run_research(question=question, config_path=config, json_output=json_output, output=output))


async def _run_research(
    *,
    question: str,
    config_path: Path,
    json_output: bool,
    output: Path | None,
) -> None:
    config = load_config(config_path)
    engine = build_engine(config)
    try:
        report = await engine.run(question)
    finally:
        await engine.close()

    rendered = json.dumps(report.model_dump(mode="json"), indent=2) if json_output else render_report_markdown(report)
    if output:
        output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered)


@app.command()
def serve(
    config: Path = typer.Option(..., "--config", "-c", exists=True, readable=True),
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8000, "--port"),
) -> None:
    settings = load_config(config)
    uvicorn.run(create_app(settings), host=host, port=port)


@benchmark_app.command("prepare")
def benchmark_prepare(
    config: Path = typer.Option(..., "--config", "-c", exists=True, readable=True),
) -> None:
    settings = load_benchmark_config(config)
    asyncio.run(BenchmarkRunner(settings, progress=_benchmark_progress).prepare())


@benchmark_app.command("run")
def benchmark_run(
    config: Path = typer.Option(..., "--config", "-c", exists=True, readable=True),
    model: list[str] = typer.Option(None, "--model", help="Run only the selected model id(s)."),
) -> None:
    settings = load_benchmark_config(config)
    validation = validate_benchmark_config(
        settings,
        selected_model_ids=model,
        allow_prompt_start_ollama=True,
        progress=_benchmark_progress,
    )
    for line in validation.checks:
        _benchmark_progress(line)
    if not validation.ok:
        raise typer.Exit(code=1)
    asyncio.run(BenchmarkRunner(settings, progress=_benchmark_progress, selected_model_ids=model).run())


@benchmark_app.command("score")
def benchmark_score(
    config: Path = typer.Option(..., "--config", "-c", exists=True, readable=True),
    model: list[str] = typer.Option(None, "--model", help="Score only the selected model id(s)."),
) -> None:
    settings = load_benchmark_config(config)
    asyncio.run(BenchmarkScorer(settings, progress=_benchmark_progress, selected_model_ids=model).score())


@benchmark_app.command("report")
def benchmark_report(
    config: Path = typer.Option(..., "--config", "-c", exists=True, readable=True),
    model: list[str] = typer.Option(None, "--model", help="Report only the selected model id(s)."),
) -> None:
    settings = load_benchmark_config(config)
    BenchmarkReporter(settings, progress=_benchmark_progress, selected_model_ids=model).report()


@benchmark_app.command("validate")
def benchmark_validate(
    config: Path = typer.Option(..., "--config", "-c", exists=True, readable=True),
    model: list[str] = typer.Option(None, "--model", help="Validate only the selected model id(s)."),
) -> None:
    settings = load_benchmark_config(config)
    validation = validate_benchmark_config(
        settings,
        selected_model_ids=model,
        allow_prompt_start_ollama=True,
        progress=_benchmark_progress,
    )
    for line in validation.checks:
        _benchmark_progress(line)
    if not validation.ok:
        raise typer.Exit(code=1)
