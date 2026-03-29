from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class Subquestion(BaseModel):
    id: str
    question: str
    rationale: str
    priority: int = Field(default=3, ge=1, le=5)


class ResearchPlan(BaseModel):
    objective: str
    reasoning_strategy: list[str] = Field(default_factory=list)
    knowledge_gaps: list[str] = Field(default_factory=list)
    subquestions: list[Subquestion] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)
    answer_checks: list[str] = Field(default_factory=list)


class SearchResult(BaseModel):
    query: str
    title: str
    url: HttpUrl | str
    snippet: str = ""
    rank: int = Field(default=1, ge=1)
    published_date: str | None = None
    provider_score: float | None = None


class SourceCandidate(BaseModel):
    source_id: str
    title: str
    url: HttpUrl | str
    snippet: str = ""
    domain: str
    matched_queries: list[str] = Field(default_factory=list)
    search_positions: list[int] = Field(default_factory=list)
    initial_score: float = Field(default=0.0, ge=0.0)


class SourceDocument(SourceCandidate):
    text: str
    content_chars: int = Field(default=0, ge=0)
    fetch_status: Literal["ok", "too_short", "error"] = "ok"
    fetch_error: str | None = None


class EvidenceItem(BaseModel):
    evidence_id: str
    subquestion_id: str
    claim: str
    quote: str
    reasoning: str
    support_level: Literal["direct", "indirect", "contextual"] = "direct"
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class SourceAssessment(BaseModel):
    source_id: str
    summary: str
    relevance_to_question: str
    usefulness_score: float = Field(default=0.5, ge=0.0, le=1.0)
    reliability_score: float = Field(default=0.5, ge=0.0, le=1.0)
    reliability_notes: list[str] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class RankedSource(BaseModel):
    source_id: str
    title: str
    url: HttpUrl | str
    domain: str
    matched_queries: list[str] = Field(default_factory=list)
    initial_score: float = Field(default=0.0, ge=0.0)
    final_score: float = Field(default=0.0, ge=0.0)
    summary: str
    usefulness_score: float = Field(default=0.0, ge=0.0, le=1.0)
    reliability_score: float = Field(default=0.0, ge=0.0, le=1.0)
    reliability_notes: list[str] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class KeyFinding(BaseModel):
    statement: str
    citations: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class ConflictRecord(BaseModel):
    topic: str
    description: str
    citations: list[str] = Field(default_factory=list)
    likely_explanation: str


class UncertaintyRecord(BaseModel):
    issue: str
    impact: str
    citations: list[str] = Field(default_factory=list)


class ResearchSynthesis(BaseModel):
    executive_summary: str
    answer_markdown: str
    key_findings: list[KeyFinding] = Field(default_factory=list)
    conflicts: list[ConflictRecord] = Field(default_factory=list)
    uncertainty: list[UncertaintyRecord] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)


class ResearchReport(BaseModel):
    question: str
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    plan: ResearchPlan
    sources: list[RankedSource]
    synthesis: ResearchSynthesis

