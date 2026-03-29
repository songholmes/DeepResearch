from __future__ import annotations

from ..config import LLMConfig, ResearchConfig, StageThinkingConfig
from ..llm.base import LLMClient
from ..prompts import render_prompt
from ..schemas import EvidenceItem, ResearchPlan, SourceAssessment, SourceDocument


class EvidenceExtractor:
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

    async def extract(
        self,
        *,
        question: str,
        plan: ResearchPlan,
        document: SourceDocument,
    ) -> SourceAssessment:
        assessment = await self._llm.generate_structured(
            schema=SourceAssessment,
            system_prompt=render_prompt("extractor_system.md"),
            user_prompt=render_prompt(
                "extractor_user.md",
                question=question,
                source_id=document.source_id,
                source_title=document.title,
                source_url=document.url,
                source_domain=document.domain,
                matched_queries=", ".join(document.matched_queries),
                initial_score=document.initial_score,
                subquestions=self._format_subquestions(plan),
                source_text=document.text[: self._research_config.max_source_chars],
                max_evidence=self._research_config.max_evidence_per_source,
            ),
            temperature=min(self._llm_config.temperature, 0.2),
            max_tokens=self._llm_config.max_tokens,
            think=self._thinking_config.extractor,
        )
        return self._sanitize_assessment(assessment, document.source_id, plan)

    def _format_subquestions(self, plan: ResearchPlan) -> str:
        lines = []
        for subquestion in plan.subquestions:
            lines.append(f"- {subquestion.id}: {subquestion.question} ({subquestion.rationale})")
        return "\n".join(lines)

    def _sanitize_assessment(
        self,
        assessment: SourceAssessment,
        source_id: str,
        plan: ResearchPlan,
    ) -> SourceAssessment:
        valid_subquestions = {item.id for item in plan.subquestions}
        evidence: list[EvidenceItem] = []
        for index, item in enumerate(assessment.evidence[: self._research_config.max_evidence_per_source], start=1):
            subquestion_id = item.subquestion_id if item.subquestion_id in valid_subquestions else plan.subquestions[0].id
            evidence.append(
                EvidenceItem(
                    evidence_id=item.evidence_id or f"{source_id}-E{index}",
                    subquestion_id=subquestion_id,
                    claim=item.claim,
                    quote=item.quote,
                    reasoning=item.reasoning,
                    support_level=item.support_level,
                    confidence=item.confidence,
                )
            )
        return SourceAssessment(
            source_id=source_id,
            summary=assessment.summary,
            relevance_to_question=assessment.relevance_to_question,
            usefulness_score=assessment.usefulness_score,
            reliability_score=assessment.reliability_score,
            reliability_notes=assessment.reliability_notes,
            evidence=evidence,
            open_questions=assessment.open_questions,
        )
