from __future__ import annotations

import asyncio
import re

from .config import AppConfig
from .fetcher import HttpArticleFetcher
from .llm.base import LLMClient
from .pipeline.extractor import EvidenceExtractor
from .pipeline.planner import ResearchPlanner
from .pipeline.ranking import aggregate_search_results, combine_documents_and_assessments
from .pipeline.synthesizer import AnswerSynthesizer
from .schemas import EvidenceItem, ResearchReport, SearchResult, SourceAssessment, SourceDocument
from .search.base import SearchClient


class DeepResearchEngine:
    def __init__(
        self,
        *,
        config: AppConfig,
        planner: ResearchPlanner,
        search: SearchClient,
        fetcher: HttpArticleFetcher,
        extractor: EvidenceExtractor,
        synthesizer: AnswerSynthesizer,
        llm: LLMClient,
    ) -> None:
        self._config = config
        self._planner = planner
        self._search = search
        self._fetcher = fetcher
        self._extractor = extractor
        self._synthesizer = synthesizer
        self._llm = llm

    async def run(self, question: str) -> ResearchReport:
        plan = await self._planner.create_plan(question)
        search_results = await self._collect_search_results(plan.search_queries)
        candidates = aggregate_search_results(search_results, question=question, plan=plan)
        top_candidates = candidates[: self._config.research.fetch_top_k]
        documents = await self._fetcher.fetch_many(top_candidates)
        usable_documents = [doc for doc in documents if doc.fetch_status == "ok"]
        assessments = await self._extract_from_documents(question, plan, usable_documents)
        ranked_sources = combine_documents_and_assessments(usable_documents, assessments)
        selected_sources = ranked_sources[: self._config.research.max_sources]
        synthesis = await self._synthesizer.synthesize(
            question=question,
            plan=plan,
            ranked_sources=selected_sources,
        )
        return ResearchReport(
            question=question,
            plan=plan,
            sources=selected_sources,
            synthesis=synthesis,
        )

    async def _collect_search_results(self, queries: list[str]) -> list[SearchResult]:
        tasks = [
            self._search.search(query, self._config.search.max_results_per_query)
            for query in queries[: self._config.research.max_queries]
        ]
        batches = await asyncio.gather(*tasks, return_exceptions=True)
        results: list[SearchResult] = []
        for batch in batches:
            if isinstance(batch, Exception):
                continue
            results.extend(batch)
        return results

    async def _extract_from_documents(
        self,
        question: str,
        plan,
        documents: list[SourceDocument],
    ) -> list[SourceAssessment]:
        semaphore = asyncio.Semaphore(self._config.research.extraction_concurrency)

        async def _guarded_extract(document: SourceDocument) -> SourceAssessment:
            async with semaphore:
                try:
                    return await self._extractor.extract(question=question, plan=plan, document=document)
                except Exception as exc:
                    return self._fallback_assessment(document, plan, str(exc))

        tasks = [_guarded_extract(document) for document in documents]
        return await asyncio.gather(*tasks)

    def _fallback_assessment(self, document: SourceDocument, plan, error: str) -> SourceAssessment:
        summary = document.text[:280].strip() or document.snippet or "Source fetched, but structured extraction failed."
        summary = re.sub(r"\s+", " ", summary)
        evidence: list[EvidenceItem] = []
        if document.snippet:
            evidence.append(
                EvidenceItem(
                    evidence_id=f"{document.source_id}-E1",
                    subquestion_id=plan.subquestions[0].id,
                    claim=document.snippet,
                    quote=document.snippet[:240],
                    reasoning="Fallback contextual evidence because model-based extraction failed.",
                    support_level="contextual",
                    confidence=0.35,
                )
            )
        return SourceAssessment(
            source_id=document.source_id,
            summary=summary,
            relevance_to_question="Fallback extraction used after a structured extraction failure.",
            usefulness_score=0.4,
            reliability_score=0.4,
            reliability_notes=[f"Fallback extraction triggered: {error}"],
            evidence=evidence,
            open_questions=["Re-run extraction for this source if it becomes decision-critical."],
        )

    async def close(self) -> None:
        await self._search.close()
        await self._fetcher.close()
        await self._llm.close()
