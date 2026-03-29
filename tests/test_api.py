from fastapi.testclient import TestClient

from deepresearch.api import create_app
from deepresearch.config import (
    AppConfig,
    LLMConfig,
    ResearchConfig,
    SearchConfig,
    UIConfig,
    UIModelProfileConfig,
)
from deepresearch.schemas import KeyFinding, ResearchPlan, ResearchReport, ResearchSynthesis, Subquestion


class FakeEngine:
    def __init__(self, calls: list[str]) -> None:
        self.calls = calls

    async def run(self, question: str) -> ResearchReport:
        self.calls.append(question)
        return ResearchReport(
            question=question,
            plan=ResearchPlan(
                objective=question,
                reasoning_strategy=["compare evidence"],
                knowledge_gaps=[],
                subquestions=[Subquestion(id="SQ1", question="What matters most?", rationale="Scope", priority=5)],
                search_queries=["test query"],
                answer_checks=["check disagreement"],
            ),
            sources=[],
            synthesis=ResearchSynthesis(
                executive_summary=f"Summary for: {question}",
                answer_markdown="Answer [S1]",
                key_findings=[KeyFinding(statement="Finding", citations=["S1"], confidence=0.8)],
                conflicts=[],
                uncertainty=[],
                follow_up_questions=[],
            ),
        )

    async def close(self) -> None:
        return None


def test_ui_root_and_session_research_flow(monkeypatch) -> None:
    calls: list[str] = []

    def fake_build_engine(_config):
        return FakeEngine(calls)

    def fake_build_engine_for_model(_config, _llm_config=None):
        return FakeEngine(calls)

    monkeypatch.setattr("deepresearch.api.build_engine", fake_build_engine)
    monkeypatch.setattr("deepresearch.api.build_engine_for_model", fake_build_engine_for_model)

    config = AppConfig(
        llm=LLMConfig(model="gpt-4o-mini", api_key="fake"),
        search=SearchConfig(api_key="fake"),
        research=ResearchConfig(),
        ui=UIConfig(
            title="Workbench",
            subtitle="Testing UI",
            max_context_turns=3,
            model_profiles=[
                UIModelProfileConfig(
                    id="qwen3.5-9b",
                    label="Qwen3.5 9B",
                    description="Local profile",
                    llm=LLMConfig(
                        model="qwen3.5:9b",
                        api_key="ollama",
                        base_url="http://127.0.0.1:11434/v1",
                        endpoint_label="ollama",
                    ),
                )
            ],
        ),
    )

    client = TestClient(create_app(config))

    root_response = client.get("/")
    assert root_response.status_code == 200
    assert "Deep Research Workbench" in root_response.text

    bootstrap = client.get("/api/bootstrap")
    assert bootstrap.status_code == 200
    bootstrap_payload = bootstrap.json()
    assert bootstrap_payload["ui"]["title"] == "Workbench"
    assert {item["id"] for item in bootstrap_payload["models"]} == {"default", "qwen3.5-9b"}

    first = client.post(
        "/api/research",
        json={
            "question": "What are the main blockers to geothermal deployment?",
            "context": "Focus on grid and permitting.",
            "model_id": "qwen3.5-9b",
        },
    )
    assert first.status_code == 200
    first_payload = first.json()
    session_id = first_payload["session"]["session_id"]
    assert first_payload["turn"]["model_id"] == "qwen3.5-9b"
    assert first_payload["report"]["question"] == "What are the main blockers to geothermal deployment?"
    assert "Additional user context" in calls[0]

    second = client.post(
        "/api/research",
        json={
            "question": "What changed in the last two years?",
            "session_id": session_id,
            "model_id": "qwen3.5-9b",
            "use_session_context": True,
        },
    )
    assert second.status_code == 200
    assert "Conversation context from previous research turns" in calls[1]

    session_response = client.get(f"/api/sessions/{session_id}")
    assert session_response.status_code == 200
    session_payload = session_response.json()
    assert len(session_payload["turns"]) == 2
