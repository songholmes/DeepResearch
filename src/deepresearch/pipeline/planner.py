from __future__ import annotations

from ..config import LLMConfig, ResearchConfig, StageThinkingConfig
from ..llm.base import LLMClient
from ..prompts import render_prompt
from ..schemas import ResearchPlan, Subquestion


class ResearchPlanner:
    def __init__(
        self,
        llm: LLMClient,
        llm_config: LLMConfig,
        research_config: ResearchConfig,
        thinking_config: StageThinkingConfig | None = None,
    ) -> None:
        self._llm = llm
        self._llm_config = llm_config
        self._research_config = research_config
        self._thinking_config = thinking_config or StageThinkingConfig()

    async def create_plan(self, question: str) -> ResearchPlan:
        plan = await self._llm.generate_structured(
            schema=ResearchPlan,
            system_prompt=render_prompt("planner_system.md"),
            user_prompt=render_prompt(
                "planner_user.md",
                question=question,
                max_subquestions=self._research_config.max_subquestions,
                max_queries=self._research_config.max_queries,
            ),
            temperature=min(self._llm_config.temperature, 0.3),
            max_tokens=self._llm_config.max_tokens,
            think=self._thinking_config.planner,
        )
        return self._sanitize_plan(plan, question)

    def _sanitize_plan(self, plan: ResearchPlan, question: str) -> ResearchPlan:
        queries = []
        seen_queries: set[str] = set()
        for query in plan.search_queries:
            normalized = " ".join(query.split()).strip()
            if normalized and normalized.lower() not in seen_queries:
                queries.append(normalized)
                seen_queries.add(normalized.lower())
        if not queries:
            queries = [question]
        queries = queries[: self._research_config.max_queries]

        subquestions: list[Subquestion] = []
        for index, subquestion in enumerate(plan.subquestions[: self._research_config.max_subquestions], start=1):
            subquestions.append(
                Subquestion(
                    id=subquestion.id or f"SQ{index}",
                    question=subquestion.question,
                    rationale=subquestion.rationale,
                    priority=subquestion.priority,
                )
            )
        if not subquestions:
            subquestions = [
                Subquestion(
                    id="SQ1",
                    question=question,
                    rationale="Fallback to the original question when planning fails to decompose it.",
                    priority=3,
                )
            ]

        return ResearchPlan(
            objective=plan.objective or question,
            reasoning_strategy=plan.reasoning_strategy,
            knowledge_gaps=plan.knowledge_gaps,
            subquestions=subquestions,
            search_queries=queries,
            answer_checks=plan.answer_checks,
        )
