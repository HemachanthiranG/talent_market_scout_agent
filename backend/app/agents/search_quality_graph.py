"""Bounded retrieval-quality graph used after job-provider retrieval is available."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal, cast

from langgraph.graph import END, START, StateGraph

from app.schemas import JobPostingNormalized, NormalizedHiringRequest, RunStatus, SearchPlan
from app.services.data_cleaning import deduplicate_postings, filter_relevant_postings
from app.services.job_collection import broaden_search_plan, has_sufficient_postings
from app.state import ResearchGraphState

PostingFetcher = Callable[[SearchPlan], list[JobPostingNormalized]]


def build_search_quality_graph(fetcher: PostingFetcher):
    def fetch_jobs_node(state: ResearchGraphState) -> dict[str, Any]:
        plan = cast(SearchPlan, state["search_plan"])
        postings = fetcher(plan)
        return {"normalized_postings": postings, "status": RunStatus.FETCHING}

    def normalize_dedupe_filter_node(state: ResearchGraphState) -> dict[str, Any]:
        postings = cast(list[JobPostingNormalized], state.get("normalized_postings", []))
        request = cast(NormalizedHiringRequest, state["normalized_request"])
        deduped = deduplicate_postings(postings)
        relevance = filter_relevant_postings(deduped.unique_postings, request)
        notes = list(state.get("run_notes", []))
        notes.append(
            f"Retrieved {len(postings)} postings; {len(deduped.unique_postings)} unique; {len(relevance.relevant_postings)} relevant; {deduped.duplicate_count} duplicates removed."
        )
        return {
            "unique_postings": list(deduped.unique_postings),
            "relevant_postings": list(relevance.relevant_postings),
            "excluded_records": [posting.model_dump(mode="json") for posting in relevance.excluded_postings],
            "run_notes": notes,
        }

    def route_after_sufficiency(state: ResearchGraphState) -> Literal["broaden", "analyze"]:
        relevant_count = len(state.get("relevant_postings", []))
        target = state["target_postings"]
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

    def analysis_placeholder_node(state: ResearchGraphState) -> dict[str, Any]:
        notes = list(state.get("run_notes", []))
        relevant_count = len(state.get("relevant_postings", []))
        if relevant_count < state["target_postings"]:
            notes.append("Low sample size: broadening retries exhausted; analysis will disclose thin evidence.")
        return {"status": RunStatus.ANALYZING, "run_notes": notes}

    builder = StateGraph(ResearchGraphState)
    builder.add_node("fetch_jobs", fetch_jobs_node)
    builder.add_node("normalize_dedupe_filter", normalize_dedupe_filter_node)
    builder.add_node("broaden_search", broaden_search_node)
    builder.add_node("analysis_placeholder", analysis_placeholder_node)
    builder.add_edge(START, "fetch_jobs")
    builder.add_edge("fetch_jobs", "normalize_dedupe_filter")
    builder.add_conditional_edges(
        "normalize_dedupe_filter",
        route_after_sufficiency,
        {"broaden": "broaden_search", "analyze": "analysis_placeholder"},
    )
    builder.add_edge("broaden_search", "fetch_jobs")
    builder.add_edge("analysis_placeholder", END)
    return builder.compile()
