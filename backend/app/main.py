"""FastAPI application wiring the unified LangGraph Talent Market Scout workflow."""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Iterator

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langgraph.checkpoint.memory import MemorySaver

from app.agents.research_graph import build_research_graph, make_model_directed_fetcher
from app.config import get_settings
from app.database.checkpointer import postgres_checkpointer
from app.database.repositories import (
    InMemoryRunRepository,
    PostgresRunRepository,
    ResearchRun,
    RunAuthorizationError,
    RunNotFoundError,
)
from app.schemas import (
    ClarificationAnswerPayload,
    HiringRequest,
    RunStatus,
    SearchPlanApprovalPayload,
)
from app.services.llm import GeminiTask, model_for_task
from app.services.research_runs import ResearchRunService
from app.tools.adzuna import AdzunaClient


def _serialize_run(run: ResearchRun) -> dict[str, Any]:
    return {
        "run_id": run.run_id,
        "status": run.status.value,
        "current_stage": run.status.value,
        "original_request": run.original_request,
        "pending_interaction": run.pending_interaction,
        "counts": {},
        "created_at": run.created_at.isoformat(),
        "updated_at": run.updated_at.isoformat(),
    }


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    retryable: bool = False,
    run_id: str | None = None,
) -> JSONResponse:
    payload: dict[str, Any] = {"code": code, "message": message, "retryable": retryable}
    if run_id is not None:
        payload["run_id"] = run_id
    return JSONResponse(status_code=status_code, content={"error": payload})


@contextmanager
def _default_service_scope(app: FastAPI) -> Iterator[ResearchRunService]:
    settings = get_settings()
    adzuna_client = AdzunaClient(
        app_id=settings.adzuna_app_id.get_secret_value(),
        app_key=settings.adzuna_app_key.get_secret_value(),
    )
    primary_model = model_for_task(settings, GeminiTask.EXTRACTION)
    fallback_model = model_for_task(settings, GeminiTask.EXTRACTION, use_fallback=True)
    fetcher = make_model_directed_fetcher(
        model=primary_model,
        fallback_model=fallback_model,
        adzuna_client=adzuna_client,
        max_tool_calls=1,
    )
    if settings.database_url is not None:
        database_url = settings.database_url.get_secret_value()
        repository = PostgresRunRepository(database_url)
        repository.setup()
        with postgres_checkpointer(database_url) as checkpointer:
            graph = build_research_graph(
                fetcher=fetcher,
                checkpointer=checkpointer,
                default_country=settings.adzuna_country,
            )
            yield ResearchRunService(graph=graph, repository=repository)
    else:
        if not hasattr(app.state, "memory_repository"):
            app.state.memory_repository = InMemoryRunRepository()
            app.state.memory_checkpointer = MemorySaver()
        graph = build_research_graph(
            fetcher=fetcher,
            checkpointer=app.state.memory_checkpointer,
            default_country=settings.adzuna_country,
        )
        yield ResearchRunService(graph=graph, repository=app.state.memory_repository)


def create_app(service: ResearchRunService | None = None) -> FastAPI:
    app = FastAPI(title="Talent Market Scout API", version="0.1.0")
    frontend_origin = os.getenv("FRONTEND_ORIGIN")
    if not frontend_origin and service is None:
        try:
            frontend_origin = str(get_settings().frontend_origin).rstrip("/")
        except Exception:
            frontend_origin = None
    if frontend_origin:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[frontend_origin],
            allow_credentials=True,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "Authorization"],
        )

    @contextmanager
    def _service_ctx() -> Iterator[ResearchRunService]:
        if service is not None:
            yield service
        else:
            with _default_service_scope(app) as default_service:
                yield default_service

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return _error_response(
            status_code=422,
            code="VALIDATION_ERROR",
            message=str(exc.errors()[0]["msg"]) if exc.errors() else "Validation failed.",
        )

    @app.get("/api/health", tags=["health"])
    def health() -> dict[str, str]:
        """Liveness endpoint; never probes or discloses provider credentials."""

        return {"status": "ok", "service": "talent-market-scout-api"}

    @app.get("/api/research", tags=["research"])
    def list_research(
        x_user_id: str | None = Header(default=None),
    ) -> JSONResponse:
        with _service_ctx() as svc:
            runs = svc.list_runs(user_id=x_user_id)
        return JSONResponse(status_code=200, content={"runs": [_serialize_run(run) for run in runs]})

    @app.post("/api/research", tags=["research"])
    def create_research(
        payload: HiringRequest,
        x_user_id: str | None = Header(default=None),
    ) -> JSONResponse:
        with _service_ctx() as svc:
            run = svc.start(user_id=x_user_id, request=payload)
        return JSONResponse(status_code=201, content=_serialize_run(run))

    @app.get("/api/research/{run_id}", tags=["research"])
    def get_research(
        run_id: str,
        x_user_id: str | None = Header(default=None),
    ) -> JSONResponse:
        try:
            with _service_ctx() as svc:
                run = svc.get_run(user_id=x_user_id, run_id=run_id)
        except RunNotFoundError:
            return _error_response(status_code=404, code="RUN_NOT_FOUND", message="Research run not found.", run_id=run_id)
        except RunAuthorizationError:
            return _error_response(status_code=403, code="FORBIDDEN", message="Not authorized for this run.", run_id=run_id)
        return JSONResponse(status_code=200, content=_serialize_run(run))

    @app.post("/api/research/{run_id}/clarify", tags=["research"])
    def submit_clarification(
        run_id: str,
        payload: ClarificationAnswerPayload,
        x_user_id: str | None = Header(default=None),
    ) -> JSONResponse:
        try:
            with _service_ctx() as svc:
                run = svc.resume_clarification(user_id=x_user_id, run_id=run_id, answers=payload.answers)
        except RunNotFoundError:
            return _error_response(status_code=404, code="RUN_NOT_FOUND", message="Research run not found.", run_id=run_id)
        except RunAuthorizationError:
            return _error_response(status_code=403, code="FORBIDDEN", message="Not authorized for this run.", run_id=run_id)
        except ValueError as exc:
            return _error_response(status_code=409, code="INVALID_STATE", message=str(exc), run_id=run_id)
        return JSONResponse(status_code=200, content=_serialize_run(run))

    @app.post("/api/research/{run_id}/approve-plan", tags=["research"])
    def approve_plan(
        run_id: str,
        payload: SearchPlanApprovalPayload,
        x_user_id: str | None = Header(default=None),
    ) -> JSONResponse:
        try:
            with _service_ctx() as svc:
                run = svc.resume_plan_approval(user_id=x_user_id, run_id=run_id, approval=payload)
        except RunNotFoundError:
            return _error_response(status_code=404, code="RUN_NOT_FOUND", message="Research run not found.", run_id=run_id)
        except RunAuthorizationError:
            return _error_response(status_code=403, code="FORBIDDEN", message="Not authorized for this run.", run_id=run_id)
        except ValueError as exc:
            return _error_response(status_code=409, code="INVALID_STATE", message=str(exc), run_id=run_id)
        return JSONResponse(status_code=200, content=_serialize_run(run))

    @app.post("/api/research/{run_id}/cancel", tags=["research"])
    def cancel_research(
        run_id: str,
        x_user_id: str | None = Header(default=None),
    ) -> JSONResponse:
        try:
            with _service_ctx() as svc:
                run = svc.cancel_run(user_id=x_user_id, run_id=run_id)
        except RunNotFoundError:
            return _error_response(status_code=404, code="RUN_NOT_FOUND", message="Research run not found.", run_id=run_id)
        except RunAuthorizationError:
            return _error_response(status_code=403, code="FORBIDDEN", message="Not authorized for this run.", run_id=run_id)
        return JSONResponse(status_code=200, content=_serialize_run(run))

    @app.get("/api/research/{run_id}/report", tags=["research"])
    def get_report(
        run_id: str,
        x_user_id: str | None = Header(default=None),
    ) -> JSONResponse:
        try:
            with _service_ctx() as svc:
                run = svc.get_run(user_id=x_user_id, run_id=run_id)
                report_tuple = svc.get_report(user_id=x_user_id, run_id=run_id)
        except RunNotFoundError:
            return _error_response(status_code=404, code="RUN_NOT_FOUND", message="Research run not found.", run_id=run_id)
        except RunAuthorizationError:
            return _error_response(status_code=403, code="FORBIDDEN", message="Not authorized for this run.", run_id=run_id)
        if report_tuple is None:
            return _error_response(
                status_code=409,
                code="REPORT_NOT_READY",
                message=f"Report is not ready while run is in '{run.status.value}' status.",
                retryable=run.status not in {RunStatus.FAILED, RunStatus.CANCELLED},
                run_id=run_id,
            )
        report_json, _ = report_tuple
        return JSONResponse(status_code=200, content=report_json)

    @app.get("/api/research/{run_id}/events", tags=["research"])
    def get_events(
        run_id: str,
        x_user_id: str | None = Header(default=None),
    ) -> JSONResponse:
        try:
            with _service_ctx() as svc:
                events = svc.list_events(user_id=x_user_id, run_id=run_id)
        except RunNotFoundError:
            return _error_response(status_code=404, code="RUN_NOT_FOUND", message="Research run not found.", run_id=run_id)
        except RunAuthorizationError:
            return _error_response(status_code=403, code="FORBIDDEN", message="Not authorized for this run.", run_id=run_id)
        return JSONResponse(status_code=200, content={"run_id": run_id, "events": events})

    return app


app = create_app()
