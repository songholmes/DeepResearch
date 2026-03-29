from deepresearch.config import LLMConfig, ResearchConfig, StageThinkingConfig
from deepresearch.llm.base import LLMClient
from deepresearch.pipeline.extractor import EvidenceExtractor
from deepresearch.pipeline.planner import ResearchPlanner
from deepresearch.pipeline.synthesizer import AnswerSynthesizer
from deepresearch.schemas import (
    EvidenceItem,
    KeyFinding,
    RankedSource,
    ResearchPlan,
    ResearchSynthesis,
    SourceAssessment,
    SourceDocument,
    Subquestion,
)


class SpyLLM(LLMClient):
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        think: bool | None = None,
    ) -> str:
        raise AssertionError("This test uses generate_structured directly.")

    async def generate_structured(
        self,
        *,
        schema,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1800,
        think: bool | None = None,
    ):
        self.calls.append({"schema": schema.__name__, "think": think})
        if schema is ResearchPlan:
            return ResearchPlan(
                objective="research objective",
                reasoning_strategy=["compare evidence"],
                knowledge_gaps=[],
                subquestions=[Subquestion(id="SQ1", question="subquestion", rationale="reason", priority=5)],
                search_queries=["test query"],
                answer_checks=["check disagreements"],
            )
        if schema is SourceAssessment:
            return SourceAssessment(
                source_id="S1",
                summary="source summary",
                relevance_to_question="direct",
                usefulness_score=0.8,
                reliability_score=0.7,
                reliability_notes=[],
                evidence=[
                    EvidenceItem(
                        evidence_id="S1-E1",
                        subquestion_id="SQ1",
                        claim="claim",
                        quote="quote",
                        reasoning="reasoning",
                        support_level="direct",
                        confidence=0.8,
                    )
                ],
                open_questions=[],
            )
        if schema is ResearchSynthesis:
            return ResearchSynthesis(
                executive_summary="summary",
                answer_markdown="answer [S1]",
                key_findings=[KeyFinding(statement="finding", citations=["S1"], confidence=0.8)],
                conflicts=[],
                uncertainty=[],
                follow_up_questions=[],
            )
        raise AssertionError(f"Unexpected schema {schema}")


async def test_stage_thinking_is_forwarded_to_pipeline_components() -> None:
    llm = SpyLLM()
    llm_config = LLMConfig(model="fake", api_key="fake")
    thinking = StageThinkingConfig(planner=True, extractor=False, synthesizer=True)
    research_config = ResearchConfig()

    planner = ResearchPlanner(llm, llm_config, research_config, thinking)
    extractor = EvidenceExtractor(llm, llm_config, research_config, thinking)
    synthesizer = AnswerSynthesizer(llm, llm_config, thinking)

    plan = await planner.create_plan("What is changing?")
    await extractor.extract(
        question="What is changing?",
        plan=plan,
        document=SourceDocument(
            source_id="S1",
            title="Source",
            url="https://example.com/source",
            snippet="snippet",
            domain="example.com",
            matched_queries=["test query"],
            search_positions=[1],
            initial_score=0.8,
            text="source text",
            content_chars=1000,
            fetch_status="ok",
        ),
    )
    await synthesizer.synthesize(
        question="What is changing?",
        plan=plan,
        ranked_sources=[
            RankedSource(
                source_id="S1",
                title="Source",
                url="https://example.com/source",
                domain="example.com",
                matched_queries=["test query"],
                initial_score=0.8,
                final_score=0.9,
                summary="summary",
                usefulness_score=0.8,
                reliability_score=0.7,
                reliability_notes=[],
                evidence=[],
                open_questions=[],
            )
        ],
    )

    assert llm.calls == [
        {"schema": "ResearchPlan", "think": True},
        {"schema": "SourceAssessment", "think": False},
        {"schema": "ResearchSynthesis", "think": True},
    ]
