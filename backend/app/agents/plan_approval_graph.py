"""Distinct search-plan approval/edit/cancel LangGraph interrupt."""

from __future__ import annotations

from typing import Any, Literal, cast

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import ValidationError

from app.schemas import RunStatus, SearchPlan, SearchPlanApprovalPayload, SearchPlanDecision
from app.state import ResearchGraphState


def present_plan_node(state: ResearchGraphState) -> dict[str, Any]:
    return {
        "status": RunStatus.AWAITING_APPROVAL,
        "search_plan_version": state.get("search_plan_version", 1),
    }


def approval_node(state: ResearchGraphState) -> dict[str, Any]:
    """Pause separately from clarification; no provider call occurs before the interrupt."""

    payload = {
        "kind": "search_plan_approval",
        "version": state["search_plan_version"],
        "plan": cast(SearchPlan, state["search_plan"]).model_dump(mode="json"),
        "allowed_decisions": [decision.value for decision in SearchPlanDecision],
    }
    response = interrupt(payload)
    return {"pending_plan_approval": response if isinstance(response, dict) else {}}


def apply_approval_node(state: ResearchGraphState) -> dict[str, Any]:
    raw_response = state.get("pending_plan_approval", {})
    history = list(state.get("plan_approval_history", []))
    try:
        approval = SearchPlanApprovalPayload.model_validate(raw_response)
    except ValidationError as error:
        history.append({"version": state["search_plan_version"], "decision": "invalid", "errors": error.errors()})
        return {"plan_approval_history": history, "pending_plan_approval": {}, "status": RunStatus.AWAITING_APPROVAL}
    history.append({"version": state["search_plan_version"], "decision": approval.decision.value, "edits": approval.edits.model_dump(mode="json") if approval.edits else None})
    if approval.decision is SearchPlanDecision.CANCEL:
        return {"status": RunStatus.CANCELLED, "search_plan_approved": False, "plan_approval_history": history, "pending_plan_approval": {}}
    if approval.decision is SearchPlanDecision.EDIT:
        return {"status": RunStatus.AWAITING_APPROVAL, "search_plan": approval.edits, "search_plan_approved": None, "search_plan_version": state["search_plan_version"] + 1, "plan_approval_history": history, "pending_plan_approval": {}}
    return {"status": RunStatus.FETCHING, "search_plan_approved": True, "plan_approval_history": history, "pending_plan_approval": {}}


def route_after_approval(state: ResearchGraphState) -> Literal["approval", "fetch", "end"]:
    if state["status"] is RunStatus.CANCELLED:
        return "end"
    if state["status"] is RunStatus.FETCHING:
        return "fetch"
    return "approval"


def fetch_placeholder_node(_: ResearchGraphState) -> dict[str, Any]:
    """Milestone 7 terminal stand-in; actual retrieval is wired after approval later."""

    return {"status": RunStatus.FETCHING}


def build_plan_approval_graph(checkpointer: BaseCheckpointSaver | None = None):
    builder = StateGraph(ResearchGraphState)
    builder.add_node("present_plan", present_plan_node)
    builder.add_node("approval", approval_node)
    builder.add_node("apply_approval", apply_approval_node)
    builder.add_node("fetch_placeholder", fetch_placeholder_node)
    builder.add_edge(START, "present_plan")
    builder.add_edge("present_plan", "approval")
    builder.add_edge("approval", "apply_approval")
    builder.add_conditional_edges("apply_approval", route_after_approval, {"approval": "approval", "fetch": "fetch_placeholder", "end": END})
    builder.add_edge("fetch_placeholder", END)
    return builder.compile(checkpointer=checkpointer or MemorySaver())
