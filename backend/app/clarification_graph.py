"""Milestone 2 graph for deterministic request clarification and resume."""

from __future__ import annotations

from typing import Any, Literal, cast

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .schemas import (
    AnswerType,
    ClarificationQuestion,
    HiringRequest,
    NormalizedHiringRequest,
    RunStatus,
)
from .state import ResearchGraphState

GENERIC_ROLES = {"analyst", "designer", "developer", "engineer", "manager"}
VAGUE_ROLE_ANSWERS = GENERIC_ROLES | {"engineering", "technology", "it", "tech"}


def _clarification_questions(request: NormalizedHiringRequest) -> list[ClarificationQuestion]:
    questions: list[ClarificationQuestion] = []
    if request.role.casefold() in GENERIC_ROLES:
        questions.append(
            ClarificationQuestion(
                id="role_specialization",
                field="role",
                question="What specific role are you researching?",
                reason="The title is too broad to retrieve relevant postings reliably.",
                answer_type=AnswerType.TEXT,
                required=True,
            )
        )
    if request.location.casefold() == "texas":
        questions.append(
            ClarificationQuestion(
                id="location_scope",
                field="location",
                question="Do you mean all of Texas or a specific city in Texas? Please specify the scope.",
                reason="The geographic scope materially changes the retrieved market.",
                answer_type=AnswerType.TEXT,
                required=True,
            )
        )
    return questions


def intake_node(state: ResearchGraphState) -> dict[str, Any]:
    if "original_request" not in state:
        raise ValueError("original_request is required")
    return {"status": RunStatus.DRAFT}


def normalize_request_node(state: ResearchGraphState) -> dict[str, Any]:
    original = cast(HiringRequest, state["original_request"])
    return {"normalized_request": NormalizedHiringRequest(**original.model_dump())}


def assess_clarity_node(state: ResearchGraphState) -> dict[str, Any]:
    request = cast(NormalizedHiringRequest, state["normalized_request"])
    questions = _clarification_questions(request)
    if questions:
        return {
            "status": RunStatus.CLARIFYING,
            "clarification_questions": questions,
            "clarification_round": 1,
        }
    return {"status": RunStatus.PLANNING, "clarification_questions": []}


def route_after_clarity(state: ResearchGraphState) -> Literal["clarify", "planning"]:
    return "clarify" if state.get("clarification_questions") else "planning"


def clarification_node(state: ResearchGraphState) -> dict[str, Any]:
    """Pause with JSON-safe question data; no external side effects occur before pause."""

    payload = {
        "kind": "clarification",
        "round": state["clarification_round"],
        "questions": [question.model_dump(mode="json") for question in state["clarification_questions"]],
    }
    response = interrupt(payload)
    if not isinstance(response, dict):
        response = {}
    return {"pending_clarification_answers": response}


def _answer_is_specific(question: ClarificationQuestion, answer: Any) -> bool:
    if not isinstance(answer, str) or not answer.strip():
        return False
    if question.field == "role":
        return answer.casefold().strip() not in VAGUE_ROLE_ANSWERS
    if question.field == "location":
        return answer.casefold().strip() != "texas"
    return True


def apply_answers_node(state: ResearchGraphState) -> dict[str, Any]:
    response = state.get("pending_clarification_answers", {})
    answers = response.get("answers") if isinstance(response, dict) else None
    questions = state["clarification_questions"]
    if not isinstance(answers, dict):
        answers = {}

    updates: dict[str, Any] = {}
    invalid_ids: list[str] = []
    for question in questions:
        answer = answers.get(question.id)
        if question.required and not _answer_is_specific(question, answer):
            invalid_ids.append(question.id)
        elif _answer_is_specific(question, answer):
            updates[question.field] = answer.strip()

    history = list(state.get("clarification_history", []))
    history.append({"round": state["clarification_round"], "answers": answers, "valid": not invalid_ids})
    if invalid_ids:
        next_round = state["clarification_round"] + 1
        if next_round > 2:
            return {
                "status": RunStatus.FAILED,
                "clarification_history": history,
                "errors": [{"code": "CLARIFICATION_UNRESOLVED", "question_ids": invalid_ids}],
                "clarification_questions": [],
            }
        return {
            "status": RunStatus.CLARIFYING,
            "clarification_round": next_round,
            "clarification_history": history,
            "clarification_questions": questions,
            "pending_clarification_answers": {},
        }

    request = cast(NormalizedHiringRequest, state["normalized_request"])
    return {
        "normalized_request": request.model_copy(update=updates),
        "clarification_history": history,
        "clarification_questions": [],
        "pending_clarification_answers": {},
        "status": RunStatus.PLANNING,
    }


def route_after_answers(state: ResearchGraphState) -> Literal["clarify", "planning", "end"]:
    if state.get("status") == RunStatus.FAILED:
        return "end"
    return "clarify" if state.get("clarification_questions") else "planning"


def planning_node(_: ResearchGraphState) -> dict[str, Any]:
    """Milestone 2 terminal placeholder; search-plan construction arrives later."""

    return {"status": RunStatus.PLANNING}


def build_clarification_graph(checkpointer: BaseCheckpointSaver | None = None):
    """Compile the interrupt/resume graph with an in-memory test checkpointer by default."""

    builder = StateGraph(ResearchGraphState)
    builder.add_node("intake", intake_node)
    builder.add_node("normalize_request", normalize_request_node)
    builder.add_node("assess_clarity", assess_clarity_node)
    builder.add_node("clarification", clarification_node)
    builder.add_node("apply_answers", apply_answers_node)
    builder.add_node("planning", planning_node)
    builder.add_edge(START, "intake")
    builder.add_edge("intake", "normalize_request")
    builder.add_edge("normalize_request", "assess_clarity")
    builder.add_conditional_edges(
        "assess_clarity",
        route_after_clarity,
        {"clarify": "clarification", "planning": "planning"},
    )
    builder.add_edge("clarification", "apply_answers")
    builder.add_conditional_edges(
        "apply_answers",
        route_after_answers,
        {"clarify": "clarification", "planning": "planning", "end": END},
    )
    builder.add_edge("planning", END)
    return builder.compile(checkpointer=checkpointer or MemorySaver())
