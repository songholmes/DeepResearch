from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable
from uuid import uuid4

from pydantic import BaseModel, Field

from .config import AppConfig, LLMConfig, UIModelProfileConfig
from .schemas import ResearchReport


class UIModelDescriptor(BaseModel):
    id: str
    label: str
    description: str | None = None
    provider: str
    model: str
    endpoint_label: str | None = None
    supports_thinking_control: bool = False


class SessionTurn(BaseModel):
    turn_id: str = Field(default_factory=lambda: uuid4().hex)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    question: str
    context: str = ""
    model_id: str
    effective_question: str
    report: ResearchReport


class ResearchSession(BaseModel):
    session_id: str = Field(default_factory=lambda: uuid4().hex)
    title: str = "New Research Thread"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    turns: list[SessionTurn] = Field(default_factory=list)


class ResearchSessionSummary(BaseModel):
    session_id: str
    title: str
    updated_at: datetime
    turn_count: int
    last_question: str | None = None


class UIResearchRequest(BaseModel):
    question: str = Field(min_length=5)
    context: str = ""
    session_id: str | None = None
    model_id: str | None = None
    use_session_context: bool = True


class UISessionCreateRequest(BaseModel):
    title: str | None = None


class UIResearchResponse(BaseModel):
    session: ResearchSession
    turn: SessionTurn
    report: ResearchReport


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, ResearchSession] = {}

    def list_summaries(self) -> list[ResearchSessionSummary]:
        items: list[ResearchSessionSummary] = []
        for session in self._sessions.values():
            items.append(
                ResearchSessionSummary(
                    session_id=session.session_id,
                    title=session.title,
                    updated_at=session.updated_at,
                    turn_count=len(session.turns),
                    last_question=session.turns[-1].question if session.turns else None,
                )
            )
        items.sort(key=lambda item: item.updated_at, reverse=True)
        return items

    def create_session(self, title: str | None = None) -> ResearchSession:
        session = ResearchSession(title=title or "New Research Thread")
        self._sessions[session.session_id] = session
        return session

    def get_session(self, session_id: str) -> ResearchSession | None:
        return self._sessions.get(session_id)

    def ensure_session(self, session_id: str | None, *, title_hint: str | None = None) -> ResearchSession:
        if session_id:
            existing = self.get_session(session_id)
            if existing:
                return existing
        return self.create_session(_title_from_question(title_hint or "New Research Thread"))

    def append_turn(self, session: ResearchSession, turn: SessionTurn) -> ResearchSession:
        session.turns.append(turn)
        if session.title == "New Research Thread":
            session.title = _title_from_question(turn.question)
        session.updated_at = turn.created_at
        self._sessions[session.session_id] = session
        return session


def build_model_registry(config: AppConfig) -> tuple[list[UIModelDescriptor], dict[str, LLMConfig]]:
    profiles: list[tuple[str, str | None, LLMConfig]] = [("default", "Configured default model", config.llm)]
    for profile in config.ui.model_profiles:
        profiles.append((profile.id, profile.description, profile.llm))

    descriptors: list[UIModelDescriptor] = []
    registry: dict[str, LLMConfig] = {}
    seen_ids: set[str] = set()
    for profile_id, description, llm in profiles:
        if profile_id in seen_ids:
            continue
        seen_ids.add(profile_id)
        registry[profile_id] = llm
        descriptors.append(
            UIModelDescriptor(
                id=profile_id,
                label=_label_for_profile(profile_id, config.ui.model_profiles, llm),
                description=description,
                provider=llm.provider,
                model=llm.model,
                endpoint_label=llm.endpoint_label,
                supports_thinking_control=llm.supports_explicit_thinking_control(),
            )
        )
    return descriptors, registry


def compose_research_input(
    *,
    question: str,
    context: str,
    session: ResearchSession | None,
    use_session_context: bool,
    max_context_turns: int,
) -> str:
    sections: list[str] = []
    if session and use_session_context and session.turns and max_context_turns > 0:
        prior_turns = session.turns[-max_context_turns:]
        serialized_turns = []
        for turn in prior_turns:
            serialized_turns.append(
                "\n".join(
                    [
                        f"Previous question: {turn.question}",
                        f"Model used: {turn.model_id}",
                        f"Executive summary: {turn.report.synthesis.executive_summary}",
                        "Key findings:",
                        *[f"- {item.statement}" for item in turn.report.synthesis.key_findings[:4]],
                    ]
                )
            )
        sections.append(
            "Conversation context from previous research turns:\n"
            + "\n\n".join(serialized_turns)
        )
    if context.strip():
        sections.append(f"Additional user context:\n{context.strip()}")
    sections.append(
        "\n".join(
            [
                "Current research question:",
                question.strip(),
                "",
                "Answer the current question directly. Use prior context only when it helps maintain continuity.",
            ]
        )
    )
    return "\n\n".join(sections)


def _label_for_profile(profile_id: str, profiles: Iterable[UIModelProfileConfig], llm: LLMConfig) -> str:
    for profile in profiles:
        if profile.id == profile_id:
            return profile.label
    if profile_id == "default":
        return f"Default ({llm.model})"
    return llm.model


def _title_from_question(question: str) -> str:
    compact = " ".join(question.split()).strip()
    if not compact:
        return "New Research Thread"
    if len(compact) <= 56:
        return compact
    return compact[:53].rstrip() + "..."
