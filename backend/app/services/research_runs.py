"""Run-owned graph invocation and interruption persistence."""

from __future__ import annotations

from typing import Any

from langgraph.types import Command

from app.database.repositories import ResearchRun, RunRepository
from app.schemas import HiringRequest, MarketBrief, RunStatus, SearchPlanApprovalPayload


class ResearchRunService:
    def __init__(self, *, graph: Any, repository: RunRepository) -> None:
        self.graph = graph
        self.repository = repository

    def start(self, *, user_id: str | None, request: HiringRequest) -> ResearchRun:
        run = self.repository.create_run(user_id=user_id, original_request=request.model_dump(mode="json"))
        result = self.graph.invoke({"run_id": run.run_id, "original_request": request}, self._config(run))
        return self._persist_graph_outcome(run, result)

    def get_run(self, *, user_id: str | None, run_id: str) -> ResearchRun:
        return self.repository.get_owned_run(run_id=run_id, user_id=user_id)

    def list_runs(self, *, user_id: str | None, limit: int = 20) -> list[ResearchRun]:
        return self.repository.list_runs(user_id=user_id, limit=limit)

    def resume_clarification(self, *, user_id: str | None, run_id: str, answers: dict[str, Any]) -> ResearchRun:
        run = self.repository.get_owned_run(run_id=run_id, user_id=user_id)
        if run.status is not RunStatus.CLARIFYING:
            raise ValueError("run is not awaiting clarification")
        self.repository.record_interaction(run_id=run_id, interaction_type="clarification", payload=answers, submitted=True)
        result = self.graph.invoke(Command(resume={"answers": answers}), self._config(run))
        return self._persist_graph_outcome(run, result)

    def resume_plan_approval(
        self,
        *,
        user_id: str | None,
        run_id: str,
        approval: SearchPlanApprovalPayload,
    ) -> ResearchRun:
        run = self.repository.get_owned_run(run_id=run_id, user_id=user_id)
        if run.status is not RunStatus.AWAITING_APPROVAL:
            raise ValueError("run is not awaiting search plan approval")
        payload = approval.model_dump(mode="json")
        self.repository.record_interaction(
            run_id=run_id,
            interaction_type="search_plan_approval",
            payload=payload,
            submitted=True,
        )
        result = self.graph.invoke(Command(resume=payload), self._config(run))
        return self._persist_graph_outcome(run, result)

    def cancel_run(self, *, user_id: str | None, run_id: str) -> ResearchRun:
        run = self.repository.get_owned_run(run_id=run_id, user_id=user_id)
        if run.status in {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED}:
            return run
        updated = self.repository.update_execution(run_id=run_id, status=RunStatus.CANCELLED, pending_interaction=None)
        self.repository.record_event(run_id=run_id, event_type="status_changed", payload={"status": updated.status.value})
        return updated

    def get_report(self, *, user_id: str | None, run_id: str) -> tuple[dict[str, Any], str] | None:
        self.repository.get_owned_run(run_id=run_id, user_id=user_id)
        return self.repository.get_report(run_id=run_id)

    def list_events(self, *, user_id: str | None, run_id: str) -> list[dict[str, Any]]:
        self.repository.get_owned_run(run_id=run_id, user_id=user_id)
        return self.repository.list_events(run_id=run_id)

    @staticmethod
    def _config(run: ResearchRun) -> dict[str, dict[str, str]]:
        return {"configurable": {"thread_id": run.thread_id}}

    def _persist_graph_outcome(self, run: ResearchRun, result: dict[str, Any]) -> ResearchRun:
        pending = result.get("__interrupt__")
        if pending:
            interaction = pending[0].value
            kind = str(interaction.get("kind", "unknown"))
            self.repository.record_interaction(
                run_id=run.run_id,
                interaction_type=kind,
                payload=interaction,
                submitted=False,
            )
            status = RunStatus.AWAITING_APPROVAL if kind == "search_plan_approval" else RunStatus.CLARIFYING
        else:
            interaction = None
            raw_status = result.get("status", RunStatus.FAILED)
            status = raw_status if isinstance(raw_status, RunStatus) else RunStatus(raw_status)
            final_brief = result.get("final_brief")
            report_markdown = result.get("report_markdown", "")
            if final_brief is not None:
                brief_dict = (
                    final_brief.model_dump(mode="json")
                    if isinstance(final_brief, MarketBrief)
                    else dict(final_brief)
                )
                self.repository.save_report(
                    run_id=run.run_id,
                    report=brief_dict,
                    report_markdown=report_markdown,
                )
        updated = self.repository.update_execution(run_id=run.run_id, status=status, pending_interaction=interaction)
        self.repository.record_event(
            run_id=run.run_id,
            event_type="status_changed",
            payload={"status": updated.status.value},
        )
        return updated
