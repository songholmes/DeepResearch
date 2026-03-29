from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .config import AppConfig
from .factories import build_engine, build_engine_for_model
from .schemas import ResearchReport
from .ui import (
    SessionStore,
    SessionTurn,
    UIResearchRequest,
    UIResearchResponse,
    UISessionCreateRequest,
    build_model_registry,
    compose_research_input,
)
from .ui_page import INDEX_HTML


class ResearchRequest(BaseModel):
    question: str = Field(min_length=5)


def create_app(config: AppConfig) -> FastAPI:
    app = FastAPI(title="Deep Research API", version="0.2.0")
    session_store = SessionStore()
    model_descriptors, model_registry = build_model_registry(config)

    @app.get("/", response_class=HTMLResponse)
    async def index() -> str:
        return INDEX_HTML

    @app.get("/health")
    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/bootstrap")
    async def bootstrap() -> dict:
        return {
            "ui": {
                "title": config.ui.title,
                "subtitle": config.ui.subtitle,
                "max_context_turns": config.ui.max_context_turns,
            },
            "models": [item.model_dump(mode="json") for item in model_descriptors],
            "sessions": [item.model_dump(mode="json") for item in session_store.list_summaries()],
        }

    @app.get("/api/models")
    async def models() -> list[dict]:
        return [item.model_dump(mode="json") for item in model_descriptors]

    @app.get("/api/sessions")
    async def list_sessions() -> list[dict]:
        return [item.model_dump(mode="json") for item in session_store.list_summaries()]

    @app.post("/api/sessions")
    async def create_session(request: UISessionCreateRequest) -> dict:
        session = session_store.create_session(request.title)
        return session.model_dump(mode="json")

    @app.get("/api/sessions/{session_id}")
    async def get_session(session_id: str) -> dict:
        session = session_store.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' was not found.")
        return session.model_dump(mode="json")

    @app.post("/research", response_model=ResearchReport)
    async def research(request: ResearchRequest) -> ResearchReport:
        engine = build_engine(config)
        try:
            return await engine.run(request.question)
        finally:
            await engine.close()

    @app.post("/api/research", response_model=UIResearchResponse)
    async def research_ui(request: UIResearchRequest) -> UIResearchResponse:
        selected_model_id = request.model_id or model_descriptors[0].id
        llm_config = model_registry.get(selected_model_id)
        if llm_config is None:
            raise HTTPException(status_code=404, detail=f"Model '{selected_model_id}' is not configured.")

        session = session_store.ensure_session(request.session_id, title_hint=request.question)
        effective_question = compose_research_input(
            question=request.question,
            context=request.context,
            session=session,
            use_session_context=request.use_session_context,
            max_context_turns=config.ui.max_context_turns,
        )

        engine = build_engine_for_model(config, llm_config)
        try:
            report = await engine.run(effective_question)
        finally:
            await engine.close()

        report = report.model_copy(update={"question": request.question})
        turn = SessionTurn(
            question=request.question,
            context=request.context,
            model_id=selected_model_id,
            effective_question=effective_question,
            report=report,
        )
        session_store.append_turn(session, turn=turn)
        return UIResearchResponse(session=session, turn=turn, report=report)

    return app
