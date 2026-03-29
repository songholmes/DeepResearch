# Architecture Proposal

## Goals

This system is designed as a real research workflow rather than a single search-and-summarize call. The pipeline explicitly separates:

1. planning
2. retrieval
3. source reading
4. evidence extraction
5. ranking after reading
6. synthesis with citations and uncertainty

That separation makes it easier to swap providers, test stages independently, and support local OpenAI-compatible models that do not implement tool calling.

## Core Design

### 1. Provider Abstraction

- `LLMClient` abstracts text generation and structured JSON generation.
- `SearchClient` abstracts web search.
- `HttpArticleFetcher` abstracts source retrieval and text extraction.

The default implementation uses:

- OpenAI-compatible chat completions for hosted or local LLMs
- Tavily for search
- plain HTTP + BeautifulSoup for article fetching

### 2. Prompt Externalization

Prompts live in [`src/deepresearch/prompts`](./src/deepresearch/prompts) and are rendered at runtime. This keeps orchestration code small and lets teams iterate on behavior without rewriting the engine.

### 3. Typed Intermediate Schemas

The pipeline uses Pydantic schemas for:

- `ResearchPlan`
- `SearchResult`
- `SourceCandidate`
- `SourceDocument`
- `SourceAssessment`
- `EvidenceItem`
- `RankedSource`
- `ResearchSynthesis`
- `ResearchReport`

Those schemas make intermediate outputs auditable, testable, and serializable through both CLI and REST API surfaces.

### 4. Research Workflow

1. `ResearchPlanner` decomposes the question into subquestions and search queries.
2. `SearchClient` retrieves results for each query.
3. `aggregate_search_results` deduplicates URLs and ranks candidates heuristically before fetch.
4. `HttpArticleFetcher` reads source pages and extracts article text.
5. `EvidenceExtractor` turns each source into structured evidence with reliability and usefulness scores.
6. `combine_documents_and_assessments` reranks sources after reading them.
7. `AnswerSynthesizer` reconciles evidence, cites sources, and records uncertainty.

This is closer to a human research loop: search, shortlist, read, extract, compare, synthesize.

### 5. Honest Uncertainty

Uncertainty is not treated as an error case. It is a first-class output in `ResearchSynthesis`, alongside conflicts and follow-up questions. The prompts explicitly instruct the model to admit evidence limits and avoid overclaiming.

### 6. No Tool Calling Requirement

The system does not depend on LLM tool calling. Instead, the Python runtime owns the workflow and asks models to return strict JSON. This makes the system work with many local OpenAI-compatible backends.

## Project Tree

```text
.
├── ARCHITECTURE.md
├── README.md
├── pyproject.toml
├── examples
│   ├── USAGE.md
│   ├── config.hosted.toml
│   └── config.local.toml
├── src
│   └── deepresearch
│       ├── __init__.py
│       ├── api.py
│       ├── cli.py
│       ├── config.py
│       ├── engine.py
│       ├── factories.py
│       ├── fetcher.py
│       ├── json_utils.py
│       ├── prompts.py
│       ├── render.py
│       ├── schemas.py
│       ├── llm
│       │   ├── base.py
│       │   └── openai_compatible.py
│       ├── pipeline
│       │   ├── extractor.py
│       │   ├── planner.py
│       │   ├── ranking.py
│       │   └── synthesizer.py
│       ├── prompts
│       │   ├── extractor_system.md
│       │   ├── extractor_user.md
│       │   ├── planner_system.md
│       │   ├── planner_user.md
│       │   ├── synthesizer_system.md
│       │   └── synthesizer_user.md
│       └── search
│           ├── base.py
│           └── tavily.py
└── tests
    ├── test_engine.py
    ├── test_json_utils.py
    ├── test_planner.py
    └── test_ranking.py
```

