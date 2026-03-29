# Example Usage

## CLI Research Run

```bash
deepresearch research "How should a mid-sized manufacturer evaluate sodium-ion batteries versus lithium iron phosphate for stationary storage?" --config examples/config.hosted.toml --output report.md
```

## CLI JSON Output

```bash
deepresearch research "What are the key technical and regulatory blockers for advanced geothermal deployment in the United States?" --config examples/config.local.toml --json --output report.json
```

## Start The API

```bash
deepresearch serve --config examples/config.hosted.toml --host 127.0.0.1 --port 8000
```

## Open The Workbench UI

- Open `http://127.0.0.1:8000/`
- Use the sidebar to create or revisit research threads
- Pick a model from the dropdown
- Add optional context, then run a new research turn
- Follow-up turns can include prior session context automatically

## Call The API

```bash
curl -X POST http://127.0.0.1:8000/research \
  -H "Content-Type: application/json" \
  -d "{\"question\": \"What do recent public sources say about the viability of direct air capture at scale?\"}"
```

## Call The Session-Aware UI API

```bash
curl -X POST http://127.0.0.1:8000/api/research \
  -H "Content-Type: application/json" \
  -d "{\"question\": \"What are the main bottlenecks to geothermal deployment?\", \"context\": \"Focus on the United States\", \"model_id\": \"default\"}"
```

## Run The Benchmark Workflow

```bash
deepresearch benchmark validate --config examples/benchmark.hosted.toml
deepresearch benchmark prepare --config examples/benchmark.hosted.toml
deepresearch benchmark run --config examples/benchmark.hosted.toml
deepresearch benchmark score --config examples/benchmark.hosted.toml
deepresearch benchmark report --config examples/benchmark.hosted.toml
```

## Run Only One Model

```bash
deepresearch benchmark run --config examples/benchmark.hosted.toml --model qwen3.5-9b
deepresearch benchmark score --config examples/benchmark.hosted.toml --model qwen3.5-9b
deepresearch benchmark report --config examples/benchmark.hosted.toml --model qwen3.5-9b
```

## Benchmark Outputs

- `benchmark_artifacts/default/frozen/` contains frozen retrieval bundles
- `benchmark_artifacts/default/runs/` contains per-model raw planner and research outputs
- `benchmark_artifacts/default/scores/` contains scored benchmark records
- `benchmark_artifacts/default/reports/` contains leaderboard and audit reports

## Typical Output Characteristics

- several subquestions instead of one broad prompt
- evidence extracted from multiple URLs
- reranked sources after source reading
- answer markdown with `[S1]`, `[S2]` citations
- conflict and uncertainty sections
