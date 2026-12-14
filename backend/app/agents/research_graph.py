"""Unified end-to-end LangGraph workflow combining clarification, plan approval, retrieval, and reporting."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal, cast

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.agents.plan_approval_graph import (
    apply_approval_node,
    approval_node,
    present_plan_node,
    route_after_approval,
)
from app.clarification_graph import (
    apply_answers_node,
    assess_clarity_node,
    clarification_node,
    intake_node,
    normalize_request_node,
    route_after_answers,
    route_after_clarity,
)
from app.schemas import (
    EmploymentType,
    JobPostingNormalized,
    NormalizedHiringRequest,
    RunStatus,
    SearchPlan,
    WorkMode,
)
from app.services.data_cleaning import deduplicate_postings, filter_relevant_postings
from app.services.job_collection import broaden_search_plan, has_sufficient_postings
from app.services.market_analysis import BatchResult, merge_batch_results, split_into_batches
from app.services.report_generator import build_market_brief, export_brief_markdown
from app.state import ResearchGraphState
from app.tools.adzuna import AdzunaClient
from app.tools.job_search import (
    ToolCallingModel,
    make_job_search_tool,
    run_model_directed_job_search,
)

UnifiedPostingFetcher = Callable[[SearchPlan, NormalizedHiringRequest], list[JobPostingNormalized]]

_COUNTRY_HINTS: dict[str, tuple[str, ...]] = {
    "in": ("india", "bengaluru", "bangalore", "mumbai", "delhi", "hyderabad", "pune", "chennai", "noida", "gurgaon"),
    "us": ("usa", "united states", "u.s.", "texas", "austin", "new york", "san francisco", "seattle", "chicago", "boston", "california"),
    "gb": ("uk", "united kingdom", "london", "manchester", "birmingham", "edinburgh", "bristol"),
    "ca": ("canada", "toronto", "vancouver", "montreal", "ottawa"),
    "au": ("australia", "sydney", "melbourne", "brisbane", "perth"),
    "de": ("germany", "berlin", "munich", "frankfurt", "hamburg"),
    "sg": ("singapore",),
}


def infer_country_code(location: str, default_country: str = "in") -> str:
    lowered = location.casefold()
    for code, hints in _COUNTRY_HINTS.items():
        if any(hint in lowered for hint in hints):
            return code
    return default_country


def build_initial_search_plan(request: NormalizedHiringRequest, *, default_country: str = "in") -> SearchPlan:
    variants: list[str] = [request.role]
    if request.seniority != "all" and request.seniority.casefold() not in request.role.casefold():
        variants.append(f"{request.seniority} {request.role}")

    filters: dict[str, Any] = {}
    if request.work_mode is not WorkMode.ANY:
        filters["work_mode"] = request.work_mode.value
    if request.employment_type is not EmploymentType.ANY:
        filters["employment_type"] = request.employment_type.value
    if request.seniority != "all":
        filters["seniority"] = request.seniority

    return SearchPlan(
        title_variants=tuple(variants),
        country=infer_country_code(request.location, default_country=default_country),
        location_scope=request.location,
        date_range_days=request.date_range_days,
        target_postings=request.target_postings,
        filters=filters,
    )


def make_model_directed_fetcher(
    *,
    model: ToolCallingModel,
    adzuna_client: AdzunaClient,
    fallback_model: ToolCallingModel | None = None,
    max_tool_calls: int = 3,
) -> UnifiedPostingFetcher:
    """Create a fetcher that lets Gemini call the Adzuna @tool within a bounded call budget."""

    search_tool = make_job_search_tool(adzuna_client)

    def _fetch(plan: SearchPlan, request: NormalizedHiringRequest) -> list[JobPostingNormalized]:
        per_page = min(max(plan.target_postings, 20), 50)
        instruction = (
            f"Search for job postings matching role variants {list(plan.title_variants)} "
            f"in country='{plan.country}' and location='{plan.location_scope}' "
            f"within the last {plan.date_range_days} days. "
            f"Use results_per_page={per_page} (up to {max_tool_calls} tool calls). "
            f"Additional filters: {plan.filters or 'none'}."
        )
        try:
            _, results = run_model_directed_job_search(
                model=model,
                tool=search_tool,
                research_instruction=instruction,
                max_tool_calls=max_tool_calls,
            )
        except Exception:
            if fallback_model is None:
                raise
            _, results = run_model_directed_job_search(
                model=fallback_model,
                tool=search_tool,
                research_instruction=instruction,
                max_tool_calls=max_tool_calls,
            )

        postings: list[JobPostingNormalized] = []
        for result in results:
            for item in result.get("postings", []):
                postings.append(
                    item if isinstance(item, JobPostingNormalized) else JobPostingNormalized.model_validate(item)
                )
        return postings

    return _fetch


def build_research_graph(
    *,
    fetcher: UnifiedPostingFetcher,
    checkpointer: BaseCheckpointSaver | None = None,
    default_country: str = "in",
):
    """Compile the complete human-in-the-loop Talent Market Scout StateGraph."""

    def build_plan_node(state: ResearchGraphState) -> dict[str, Any]:
        request = cast(NormalizedHiringRequest, state["normalized_request"])
        plan = build_initial_search_plan(request, default_country=default_country)
        return {
            "status": RunStatus.PLANNING,
            "search_plan": plan,
            "search_plan_version": 1,
            "target_postings": plan.target_postings,
            "retry_count": 0,
        }

    def _to_posting_models(items: list[Any]) -> list[JobPostingNormalized]:
        return [
            item if isinstance(item, JobPostingNormalized) else JobPostingNormalized.model_validate(item)
            for item in items
        ]

    def fetch_jobs_node(state: ResearchGraphState) -> dict[str, Any]:
        plan = cast(SearchPlan, state["search_plan"])
        request = cast(NormalizedHiringRequest, state["normalized_request"])
        existing = list(state.get("normalized_postings", []))
        errors = list(state.get("errors", []))
        notes = list(state.get("run_notes", []))
        try:
            fetched = fetcher(plan, request)
            combined = existing + [item.model_dump(mode="json") for item in fetched]
            return {
                "normalized_postings": combined,
                "status": RunStatus.FETCHING,
                "target_postings": plan.target_postings,
            }
        except Exception as error:
            errors.append({"code": "FETCH_ERROR", "message": str(error)})
            notes.append(f"Job retrieval encountered an error: {error}")
            return {
                "normalized_postings": existing,
                "errors": errors,
                "run_notes": notes,
                "status": RunStatus.FETCHING,
                "target_postings": plan.target_postings,
            }

    def normalize_dedupe_filter_node(state: ResearchGraphState) -> dict[str, Any]:
        postings = _to_posting_models(list(state.get("normalized_postings", [])))
        request = cast(NormalizedHiringRequest, state["normalized_request"])
        deduped = deduplicate_postings(postings)
        relevance = filter_relevant_postings(deduped.unique_postings, request)
        notes = list(state.get("run_notes", []))
        notes.append(
            f"Retrieved {len(postings)} postings; {len(deduped.unique_postings)} unique; "
            f"{len(relevance.relevant_postings)} relevant; {deduped.duplicate_count} duplicates removed."
        )
        return {
            "unique_postings": [posting.model_dump(mode="json") for posting in deduped.unique_postings],
            "relevant_postings": [posting.model_dump(mode="json") for posting in relevance.relevant_postings],
            "excluded_records": [posting.model_dump(mode="json") for posting in relevance.excluded_postings],
            "run_notes": notes,
        }

    def route_after_sufficiency(state: ResearchGraphState) -> Literal["broaden", "analyze"]:
        relevant_count = len(state.get("relevant_postings", []))
        target = state.get("target_postings") or cast(SearchPlan, state["search_plan"]).target_postings
        if has_sufficient_postings(relevant_count=relevant_count, target_postings=target):
            return "analyze"
        return "broaden" if state.get("retry_count", 0) < 2 else "analyze"

    def broaden_search_node(state: ResearchGraphState) -> dict[str, Any]:
        retry_count = state.get("retry_count", 0)
        decision = broaden_search_plan(cast(SearchPlan, state["search_plan"]), retry_count)
        notes = list(state.get("run_notes", []))
        notes.append(f"Broadening retry {retry_count + 1}: {decision.reason} Changes: {decision.changed_parameters}")
        return {
            "search_plan": decision.plan,
            "retry_count": retry_count + 1,
            "run_notes": notes,
            "status": RunStatus.RETRYING,
        }

    def analyze_market_node(state: ResearchGraphState) -> dict[str, Any]:
        relevant = _to_posting_models(list(state.get("relevant_postings", [])))
        batches = split_into_batches(relevant, batch_size=200)
        batch_results = [
            BatchResult(batch_id=batch.batch_id, posting_ids=batch.posting_ids, status="completed")
            for batch in batches
        ]
        completed_ids, failed_batches = merge_batch_results(batch_results)
        notes = list(state.get("run_notes", []))
        if len(batches) > 1:
            notes.append(f"Processed {len(relevant)} relevant postings across {len(batches)} batches.")
        target = state.get("target_postings") or cast(SearchPlan, state["search_plan"]).target_postings
        if len(relevant) < target:
            notes.append("Low sample size: broadening retries exhausted or partial; analysis discloses thin evidence.")
        return {
            "status": RunStatus.ANALYZING,
            "batch_jobs": [batch.model_dump(mode="json") for batch in batches],
            "batch_results": [result.model_dump(mode="json") for result in batch_results],
            "analysis_results": {"completed_ids": list(completed_ids), "failed_batches": list(failed_batches)},
            "run_notes": notes,
        }

    def generate_report_node(state: ResearchGraphState) -> dict[str, Any]:
        request = cast(NormalizedHiringRequest, state["normalized_request"])
        relevant = _to_posting_models(list(state.get("relevant_postings", [])))
        raw_postings = state.get("normalized_postings", [])
        unique_postings = state.get("unique_postings", [])
        qa_history = tuple(
            {"round": item.get("round"), "answers": item.get("answers", {}), "valid": item.get("valid", True)}
            for item in state.get("clarification_history", [])
        )
        error_messages = tuple(str(err.get("message", err.get("code", "error"))) for err in state.get("errors", []))
        failed_batches = tuple(state.get("analysis_results", {}).get("failed_batches", []))
        brief = build_market_brief(
            run_id=state.get("run_id", "local-run"),
            request=request,
            postings=relevant,
            retrieved_count=len(raw_postings),
            unique_count=len(unique_postings),
            retries=state.get("retry_count", 0),
            questions_and_answers=qa_history,
            assumptions=tuple(state.get("assumptions", [])),
            errors=error_messages,
            failed_batch_ids=failed_batches,
        )
        markdown = export_brief_markdown(brief)
        return {
            "final_brief": brief.model_dump(mode="json"),
            "report_markdown": markdown,
            "status": RunStatus.COMPLETED,
        }

    builder = StateGraph(ResearchGraphState)
    builder.add_node("intake", intake_node)
    builder.add_node("normalize_request", normalize_request_node)
    builder.add_node("assess_clarity", assess_clarity_node)
    builder.add_node("clarification", clarification_node)
    builder.add_node("apply_answers", apply_answers_node)
    builder.add_node("build_plan", build_plan_node)
    builder.add_node("present_plan", present_plan_node)
    builder.add_node("approval", approval_node)
    builder.add_node("apply_approval", apply_approval_node)
    builder.add_node("fetch_jobs", fetch_jobs_node)
    builder.add_node("normalize_dedupe_filter", normalize_dedupe_filter_node)
    builder.add_node("broaden_search", broaden_search_node)
    builder.add_node("analyze_market", analyze_market_node)
    builder.add_node("generate_report", generate_report_node)

    builder.add_edge(START, "intake")
    builder.add_edge("intake", "normalize_request")
    builder.add_edge("normalize_request", "assess_clarity")
    builder.add_conditional_edges(
        "assess_clarity",
        route_after_clarity,
        {"clarify": "clarification", "planning": "build_plan"},
    )
    builder.add_edge("clarification", "apply_answers")
    builder.add_conditional_edges(
        "apply_answers",
        route_after_answers,
        {"clarify": "clarification", "planning": "build_plan", "end": END},
    )
    builder.add_edge("build_plan", "present_plan")
    builder.add_edge("present_plan", "approval")
    builder.add_edge("approval", "apply_approval")
    builder.add_conditional_edges(
        "apply_approval",
        route_after_approval,
        {"approval": "approval", "fetch": "fetch_jobs", "end": END},
    )
    builder.add_edge("fetch_jobs", "normalize_dedupe_filter")
    builder.add_conditional_edges(
        "normalize_dedupe_filter",
        route_after_sufficiency,
        {"broaden": "broaden_search", "analyze": "analyze_market"},
    )
    builder.add_edge("broaden_search", "fetch_jobs")
    builder.add_edge("analyze_market", "generate_report")
    builder.add_edge("generate_report", END)

    return builder.compile(checkpointer=checkpointer or MemorySaver())
