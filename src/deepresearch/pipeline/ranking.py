from __future__ import annotations

import math
import re
from collections import defaultdict
from urllib.parse import urlparse, urlunparse

from ..fetcher import domain_from_url
from ..schemas import RankedSource, ResearchPlan, SearchResult, SourceAssessment, SourceCandidate, SourceDocument


STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
}


def normalize_url(url: str) -> str:
    parsed = urlparse(url)
    cleaned = parsed._replace(fragment="", query="")
    normalized_path = cleaned.path.rstrip("/") or "/"
    cleaned = cleaned._replace(path=normalized_path)
    return urlunparse(cleaned)


def tokenize(text: str) -> set[str]:
    tokens = set(re.findall(r"[a-zA-Z0-9]{3,}", text.lower()))
    return {token for token in tokens if token not in STOPWORDS}


def score_search_result(result: SearchResult, question: str, plan: ResearchPlan) -> float:
    question_tokens = tokenize(question)
    plan_tokens = tokenize(" ".join(item.question for item in plan.subquestions))
    source_tokens = tokenize(f"{result.title} {result.snippet}")
    overlap = len((question_tokens | plan_tokens) & source_tokens)
    overlap_score = min(overlap / 8.0, 1.0)
    rank_score = 1.0 / math.sqrt(result.rank)
    provider_score = result.provider_score if result.provider_score is not None else 0.5
    return round((0.45 * overlap_score) + (0.35 * rank_score) + (0.20 * provider_score), 4)


def aggregate_search_results(
    results: list[SearchResult],
    *,
    question: str,
    plan: ResearchPlan,
) -> list[SourceCandidate]:
    grouped: dict[str, list[SearchResult]] = defaultdict(list)
    for result in results:
        grouped[normalize_url(str(result.url))].append(result)

    candidates: list[SourceCandidate] = []
    for index, (normalized, items) in enumerate(grouped.items(), start=1):
        best = min(items, key=lambda item: item.rank)
        base_score = max(score_search_result(item, question, plan) for item in items)
        query_bonus = min((len({item.query for item in items}) - 1) * 0.08, 0.2)
        candidates.append(
            SourceCandidate(
                source_id=f"S{index}",
                title=best.title,
                url=normalized,
                snippet=best.snippet,
                domain=domain_from_url(normalized),
                matched_queries=sorted({item.query for item in items}),
                search_positions=sorted(item.rank for item in items),
                initial_score=round(base_score + query_bonus, 4),
            )
        )
    return sorted(candidates, key=lambda item: item.initial_score, reverse=True)


def combine_documents_and_assessments(
    documents: list[SourceDocument],
    assessments: list[SourceAssessment],
) -> list[RankedSource]:
    by_source_id = {assessment.source_id: assessment for assessment in assessments}
    ranked_sources: list[RankedSource] = []
    for document in documents:
        assessment = by_source_id.get(document.source_id)
        if not assessment:
            continue
        evidence_density = min(len(assessment.evidence) / 5.0, 1.0)
        final_score = round(
            (document.initial_score * 0.40)
            + (assessment.usefulness_score * 0.30)
            + (assessment.reliability_score * 0.20)
            + (evidence_density * 0.10),
            4,
        )
        ranked_sources.append(
            RankedSource(
                source_id=document.source_id,
                title=document.title,
                url=document.url,
                domain=document.domain,
                matched_queries=document.matched_queries,
                initial_score=document.initial_score,
                final_score=final_score,
                summary=assessment.summary,
                usefulness_score=assessment.usefulness_score,
                reliability_score=assessment.reliability_score,
                reliability_notes=assessment.reliability_notes,
                evidence=assessment.evidence,
                open_questions=assessment.open_questions,
            )
        )
    return sorted(ranked_sources, key=lambda item: item.final_score, reverse=True)

