"""Typed LangGraph state contract; graph nodes arrive in Milestone 2."""

from __future__ import annotations

from datetime import datetime
from typing import Any, TypedDict

from .schemas import ClarificationQuestion, HiringRequest, MarketBrief, NormalizedHiringRequest, RunStatus, SearchPlan


class ResearchGraphState(TypedDict, total=False):
    run_id: str
    user_id: str | None
    thread_id: str
    status: RunStatus
    created_at: datetime
    updated_at: datetime
    original_request: HiringRequest
    normalized_request: NormalizedHiringRequest
    request_validation: dict[str, Any]
    clarification_questions: list[ClarificationQuestion]
    clarification_round: int
    clarification_history: list[dict[str, Any]]
    pending_clarification_answers: dict[str, Any]
    search_plan: SearchPlan
    search_plan_approved: bool | None
    search_plan_version: int
    plan_approval_history: list[dict[str, Any]]
    pending_plan_approval: dict[str, Any]
    search_tool_calls: list[dict[str, Any]]
    raw_postings: list[dict[str, Any]]
    normalized_postings: list[dict[str, Any]]
    unique_postings: list[dict[str, Any]]
    relevant_postings: list[dict[str, Any]]
    retry_count: int
    target_postings: int
    batch_jobs: list[dict[str, Any]]
    batch_results: list[dict[str, Any]]
    market_metrics: dict[str, Any]
    analysis_results: dict[str, Any]
    final_brief: MarketBrief
    report_markdown: str
    run_notes: list[str]
    errors: list[dict[str, Any]]
    assumptions: list[str]
    excluded_records: list[dict[str, Any]]
