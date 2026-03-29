from deepresearch.config import AppConfig, LLMConfig, ResearchConfig, SearchConfig
from deepresearch.engine import DeepResearchEngine
from deepresearch.schemas import (
    ConflictRecord,
    EvidenceItem,
    KeyFinding,
    RankedSource,
    ResearchPlan,
    ResearchSynthesis,
    SearchResult,
    SourceAssessment,
    SourceCandidate,
    SourceDocument,
    Subquestion,
    UncertaintyRecord,
)


class FakePlanner:
    async def create_plan(self, question: str) -> ResearchPlan:
        return ResearchPlan(
            objective=question,
            reasoning_strategy=["Split technical and policy evidence"],
            knowledge_gaps=[],
            subquestions=[
                Subquestion(id="SQ1", question="What are the technical blockers?", rationale="Engineering feasibility", priority=5),
                Subquestion(id="SQ2", question="What are the policy blockers?", rationale="Deployment feasibility", priority=4),
            ],
            search_queries=["fusion technical blockers", "fusion policy blockers"],
            answer_checks=["Reconcile disagreements"],
        )


class FakeSearch:
    async def search(self, query: str, limit: int) -> list[SearchResult]:
        mapping = {
            "fusion technical blockers": [
                SearchResult(
                    query=query,
                    title="Engineering challenges in fusion",
                    url="https://example.com/engineering",
                    snippet="Materials, tritium, and reliability remain hard problems.",
                    rank=1,
                    provider_score=0.8,
                )
            ],
            "fusion policy blockers": [
                SearchResult(
                    query=query,
                    title="Fusion regulation overview",
                    url="https://example.org/policy",
                    snippet="Licensing and supply chains may slow deployment.",
                    rank=1,
                    provider_score=0.7,
                )
            ],
        }
        return mapping[query][:limit]

    async def close(self) -> None:
        return None


class FakeFetcher:
    async def fetch_many(self, candidates: list[SourceCandidate]) -> list[SourceDocument]:
        payloads = {
            "https://example.com/engineering": SourceDocument(
                **candidates[0].model_dump(),
                text="Fusion systems still face difficult materials and maintenance challenges.",
                content_chars=2000,
                fetch_status="ok",
            ),
            "https://example.org/policy": SourceDocument(
                **candidates[1].model_dump(),
                text="Regulatory uncertainty and supply chain constraints remain unresolved.",
                content_chars=1800,
                fetch_status="ok",
            ),
        }
        return [payloads[str(candidate.url)] for candidate in candidates]

    async def close(self) -> None:
        return None


class FakeExtractor:
    async def extract(self, *, question: str, plan: ResearchPlan, document: SourceDocument) -> SourceAssessment:
        if document.source_id == "S1":
            return SourceAssessment(
                source_id=document.source_id,
                summary="Engineering constraints remain unresolved.",
                relevance_to_question="Directly addresses technical feasibility.",
                usefulness_score=0.9,
                reliability_score=0.75,
                reliability_notes=["Explains core engineering risks."],
                evidence=[
                    EvidenceItem(
                        evidence_id="S1-E1",
                        subquestion_id="SQ1",
                        claim="Materials durability remains a major blocker.",
                        quote="materials and maintenance challenges",
                        reasoning="Direct statement about technical barriers.",
                        support_level="direct",
                        confidence=0.88,
                    )
                ],
                open_questions=[],
            )
        return SourceAssessment(
            source_id=document.source_id,
            summary="Policy and supply chain risk could delay scaling.",
            relevance_to_question="Directly addresses deployment conditions.",
            usefulness_score=0.82,
            reliability_score=0.7,
            reliability_notes=["Good overview but somewhat high level."],
            evidence=[
                EvidenceItem(
                    evidence_id="S2-E1",
                    subquestion_id="SQ2",
                    claim="Licensing and supply chain uncertainty remain material blockers.",
                    quote="Regulatory uncertainty and supply chain constraints remain unresolved.",
                    reasoning="Direct statement about policy barriers.",
                    support_level="direct",
                    confidence=0.85,
                )
            ],
            open_questions=["How fast could licensing norms stabilize?"],
        )


class FakeSynthesizer:
    async def synthesize(self, *, question: str, plan: ResearchPlan, ranked_sources: list[RankedSource]) -> ResearchSynthesis:
        return ResearchSynthesis(
            executive_summary="Fusion deployment is constrained by both engineering and policy bottlenecks.",
            answer_markdown="Current public evidence suggests engineering reliability and regulatory readiness are both limiting factors [S1][S2].",
            key_findings=[
                KeyFinding(
                    statement="Materials durability is still a core technical bottleneck.",
                    citations=["S1"],
                    confidence=0.88,
                ),
                KeyFinding(
                    statement="Licensing and supply chains may slow commercialization timelines.",
                    citations=["S2"],
                    confidence=0.84,
                ),
            ],
            conflicts=[
                ConflictRecord(
                    topic="Primary bottleneck",
                    description="Technical sources emphasize engineering maturity, while policy sources emphasize deployment readiness.",
                    citations=["S1", "S2"],
                    likely_explanation="The bottleneck depends on whether the comparison is about physical feasibility or near-term commercialization.",
                )
            ],
            uncertainty=[
                UncertaintyRecord(
                    issue="Timeline confidence",
                    impact="Public sources do not tightly constrain when these blockers will be solved.",
                    citations=["S1", "S2"],
                )
            ],
            follow_up_questions=["Which specific reactor designs have the clearest licensing path?"],
        )


class FakeLLM:
    async def close(self) -> None:
        return None


async def test_engine_runs_end_to_end_with_ranked_sources() -> None:
    config = AppConfig(
        llm=LLMConfig(model="fake", api_key="fake"),
        search=SearchConfig(api_key="fake"),
        research=ResearchConfig(max_sources=2, fetch_top_k=5),
    )
    engine = DeepResearchEngine(
        config=config,
        planner=FakePlanner(),
        search=FakeSearch(),
        fetcher=FakeFetcher(),
        extractor=FakeExtractor(),
        synthesizer=FakeSynthesizer(),
        llm=FakeLLM(),
    )

    report = await engine.run("What are the main blockers to commercial fusion deployment?")

    assert report.plan.subquestions[0].id == "SQ1"
    assert len(report.sources) == 2
    assert report.sources[0].source_id == "S1"
    assert "[S1][S2]" in report.synthesis.answer_markdown
    assert report.synthesis.conflicts[0].citations == ["S1", "S2"]
