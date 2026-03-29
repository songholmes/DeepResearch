from __future__ import annotations

import json

from ..config import LLMConfig, StageThinkingConfig
from ..llm.base import LLMClient
from ..prompts import render_prompt
from ..schemas import RankedSource, ResearchPlan, ResearchSynthesis


class AnswerSynthesizer:
    def __init__(
        self,
        llm: LLMClient,
        llm_config: LLMConfig,
        thinking_config: StageThinkingConfig | None = None,
    ) -> None:
        self._llm = llm
        self._llm_config = llm_config
        self._thinking_config = thinking_config or StageThinkingConfig()

    async def synthesize(
        self,
        *,
        question: str,
        plan: ResearchPlan,
        ranked_sources: list[RankedSource],
    ) -> ResearchSynthesis:
        evidence_payload = [
            {
                "source_id": source.source_id,
                "title": source.title,
                "url": str(source.url),
                "summary": source.summary,
                "usefulness_score": source.usefulness_score,
                "reliability_score": source.reliability_score,
                "reliability_notes": source.reliability_notes,
                "matched_queries": source.matched_queries,
                "evidence": [item.model_dump() for item in source.evidence],
            }
            for source in ranked_sources
        ]
        synthesis = await self._llm.generate_structured(
            schema=ResearchSynthesis,
            system_prompt=render_prompt("synthesizer_system.md"),
            user_prompt=render_prompt(
                "synthesizer_user.md",
                question=question,
                plan=json.dumps(plan.model_dump(), indent=2, ensure_ascii=False),
                evidence=json.dumps(evidence_payload, indent=2, ensure_ascii=False),
            ),
            temperature=min(self._llm_config.temperature, 0.25),
            max_tokens=self._llm_config.max_tokens,
            think=self._thinking_config.synthesizer,
        )
        return self._sanitize_synthesis(synthesis, ranked_sources)

    def _sanitize_synthesis(
        self,
        synthesis: ResearchSynthesis,
        ranked_sources: list[RankedSource],
    ) -> ResearchSynthesis:
        valid_citations = {source.source_id for source in ranked_sources}

        def _filter_citations(values: list[str]) -> list[str]:
            return [value for value in values if value in valid_citations]

        for finding in synthesis.key_findings:
            finding.citations = _filter_citations(finding.citations)
        for item in synthesis.conflicts:
            item.citations = _filter_citations(item.citations)
        for item in synthesis.uncertainty:
            item.citations = _filter_citations(item.citations)
        return synthesis
