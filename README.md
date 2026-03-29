# Deep Research

Deep Research is a production-oriented Python scaffold for multi-step web research. It plans the investigation, searches the web, reads sources, extracts structured evidence, reranks sources after reading them, and synthesizes a citation-backed answer with explicit uncertainty.

## What It Supports

- multi-step planning instead of one-shot summarization
- modular provider abstraction
- public hosted APIs and local OpenAI-compatible LLM endpoints
- external prompt files
- typed intermediate schemas with Pydantic
- explicit conflicts and uncertainty in outputs
- models without tool calling
- CLI and REST API entrypoints
- tests for core orchestration and ranking logic

## Install

```bash
pip install -e .[dev]
```

## Quick Start

1. Pick a config file from [`examples/config.hosted.toml`](./examples/config.hosted.toml) or [`examples/config.local.toml`](./examples/config.local.toml).
2. Export the required environment variables.
3. Run the CLI:

```bash
deepresearch research "What are the biggest bottlenecks in commercial fusion energy deployment over the next decade?" --config examples/config.hosted.toml
```

4. Or start the API:

```bash
deepresearch serve --config examples/config.hosted.toml --host 127.0.0.1 --port 8000
```

Then open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) for the built-in research workbench UI. The root route is now a lightweight ChatGPT/Perplexity-style interface with:

- thread history in the left sidebar
- question and context inputs
- per-turn model selection
- in-memory session continuity across turns
- executive summary, answer, findings, uncertainty, and source cards

## Benchmarking Models

The repo also includes a reproducible benchmark layer for comparing research models on:

- frozen-retrieval research quality
- planner quality
- latency and estimated cost

Hosted example:

```bash
deepresearch benchmark validate --config examples/benchmark.hosted.toml
deepresearch benchmark prepare --config examples/benchmark.hosted.toml
deepresearch benchmark run --config examples/benchmark.hosted.toml
deepresearch benchmark score --config examples/benchmark.hosted.toml
deepresearch benchmark report --config examples/benchmark.hosted.toml
```

What each benchmark step does:

- `validate`
  Checks whether the configured endpoints are reachable before a benchmark run. If a selected model points at Ollama and the local Ollama endpoint is not up, the CLI can prompt to start `ollama serve` and wait for it to become ready.
- `prepare`
  Builds the frozen benchmark evidence set. This step does not run the candidate comparison models. Instead, it uses `[prepare].reference_app_config` one time to create a shared set of search queries, search results, and fetched source documents under `artifacts_dir/frozen/`. All compared models later reuse the same frozen retrieval bundle so the benchmark stays fair.
- `run`
  Runs the actual candidate models. For each selected model and each benchmark question, it writes two raw outputs under `artifacts_dir/runs/<model_id>/`: a `planner_quality` result and a `frozen_retrieval` research result.
- `score`
  Turns raw run outputs into benchmark scores. It computes deterministic metrics such as citation validity, structured robustness, source triage, latency, and estimated cost, and can optionally call a fixed judge model for coverage, conflict handling, and uncertainty scoring. With `--model`, it only replaces score records for that model and preserves the others.
- `report`
  Aggregates scored results into leaderboard and per-question reports. Without `--model`, it writes the global benchmark reports. With `--model`, it writes model-specific report files such as `leaderboard.<model_id>.json` and leaves the global leaderboard untouched.

Run a single model only:

```bash
deepresearch benchmark run --config examples/benchmark.hosted.toml --model gpt-5.4-mini
deepresearch benchmark score --config examples/benchmark.hosted.toml --model gpt-5.4-mini
deepresearch benchmark report --config examples/benchmark.hosted.toml --model gpt-5.4-mini
```

Recommended workflow:

1. Run `validate` first.
2. Run `prepare` once for the dataset you want to use.
3. Run `run`, `score`, and `report` either for all models or one model at a time with `--model`.
4. If you rerun a single model, use `--model` on both `score` and `report` so only that model is refreshed.

Artifacts are written under the configured `artifacts_dir`, including:

- `frozen/`
- `runs/`
- `scores/`
- `reports/leaderboard.csv`
- `reports/leaderboard.json`
- `reports/per_question_scores.csv`
- `reports/model_summary.md`
- `reports/judge_audit_sample.jsonl`

## Workflow

The system follows this runtime flow:

1. `ResearchPlanner` decomposes the question.
2. `TavilySearchClient` runs multiple targeted searches.
3. `aggregate_search_results` deduplicates and pre-ranks candidate URLs.
4. `HttpArticleFetcher` fetches and cleans source text.
5. `EvidenceExtractor` reads each source and extracts evidence with confidence and reliability scoring.
6. `combine_documents_and_assessments` reranks sources after the source has actually been read.
7. `AnswerSynthesizer` produces a final citation-backed answer, plus conflicts and uncertainty.

## Output Shape

The REST API returns a `ResearchReport` JSON object containing:

- `plan`
- `sources`
- `synthesis`

The synthesized answer includes:

- inline citations like `[S1]`
- key findings with citation lists
- conflict reconciliation
- explicit uncertainty
- follow-up questions when evidence is incomplete

## Configuration

Configuration is TOML-based. Secrets can be direct values or `env:VARIABLE_NAME`.

Example fields:

- `llm.base_url`
- `llm.model`
- `llm.api_key`
- `llm.endpoint_label`
- `search.api_key`
- `research.max_sources`
- `research.max_source_chars`

Stage-specific thinking can be configured separately from the model itself:

```toml
[thinking]
planner = true
extractor = false
synthesizer = false
judge = false
```

Design notes:

- The config expresses a stage preference, not a guarantee.
- Deep Research only sends explicit `think` control when the endpoint is recognized as supporting it, such as Ollama.
- Other OpenAI-compatible providers keep working normally because unsupported endpoints simply ignore these settings and receive no extra thinking parameter.
- For benchmarks, the equivalent settings live under `[runtime.thinking]`.

Example benchmark runtime thinking config:

```toml
[runtime.thinking]
planner = true
extractor = false
synthesizer = false
judge = false
```

This makes it easy to test patterns like "planner thinks, extractor stays strict" for local Qwen models while remaining compatible with hosted APIs that do not expose explicit thinking controls.

The UI can also expose multiple model choices from a single server config:

```toml
[ui]
title = "Deep Research Workbench"
subtitle = "Hosted or local research models with persistent threads."
max_context_turns = 4

[[ui.model_profiles]]
id = "gpt-5.4-mini"
label = "GPT-5.4 Mini"
description = "Higher-quality planning and synthesis."

[ui.model_profiles.llm]
provider = "openai_compatible"
base_url = "https://api.openai.com/v1"
api_key = "env:OPENAI_API_KEY"
model = "gpt-5.4-mini"
temperature = 0.1
max_tokens = 2200
timeout_seconds = 120
```

Notes on UI model selection:

- The server always exposes the base `llm` config as a `default` model choice.
- Additional `[[ui.model_profiles]]` entries appear in the model picker.
- Each turn can choose a different model without restarting the server.
- Session continuity is kept in memory while the FastAPI process is running.

## Testing

```bash
pytest
```

## Notes

- The default search provider is Tavily.
- The default LLM client uses the OpenAI-compatible chat completions API.
- No tool calling is required.
- Local models still need a web search provider unless you add a local search implementation.
- The benchmark defaults to a bundled 30-question dataset under `deepresearch.benchmark.data`.

See [`ARCHITECTURE.md`](./ARCHITECTURE.md) for the architecture proposal and project tree, and [`examples/USAGE.md`](./examples/USAGE.md) for end-to-end examples.
