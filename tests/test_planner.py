from deepresearch.config import LLMConfig, ResearchConfig
from deepresearch.llm.base import LLMClient
from deepresearch.pipeline.planner import ResearchPlanner
from deepresearch.schemas import ResearchPlan, Subquestion


class FakePlannerLLM(LLMClient):
    def __init__(self) -> None:
        self.last_think: bool | None = None

    async def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        think: bool | None = None,
    ) -> str:
        raise AssertionError("This fake should not use complete().")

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
        self.last_think = think
        return ResearchPlan(
            objective="Investigate geothermal blockers",
            reasoning_strategy=["Compare engineering and regulatory constraints"],
            knowledge_gaps=["Grid interconnection timelines"],
            subquestions=[
                Subquestion(id="", question="What are the drilling constraints?", rationale="Technical feasibility", priority=5),
                Subquestion(id="", question="What are the permitting constraints?", rationale="Deployment speed", priority=4),
            ],
            search_queries=["geothermal drilling bottlenecks", "geothermal permitting bottlenecks", "geothermal drilling bottlenecks"],
            answer_checks=["Note disagreements between engineering and policy sources"],
        )


async def test_planner_sanitizes_duplicates_and_ids() -> None:
    llm = FakePlannerLLM()
    planner = ResearchPlanner(
        llm,
        LLMConfig(model="fake", api_key="fake"),
        ResearchConfig(max_subquestions=5, max_queries=4),
    )
    plan = await planner.create_plan("What blocks advanced geothermal deployment?")

    assert plan.subquestions[0].id == "SQ1"
    assert plan.subquestions[1].id == "SQ2"
    assert len(plan.search_queries) == 2
    assert llm.last_think is None
