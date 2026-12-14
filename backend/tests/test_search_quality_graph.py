from datetime import UTC, datetime

from app.agents.search_quality_graph import build_search_quality_graph
from app.schemas import JobPostingNormalized, NormalizedHiringRequest, RunStatus, SearchPlan


def _posting() -> JobPostingNormalized:
    return JobPostingNormalized(source="adzuna", source_job_id="one", title="Data Analyst", employer="Acme Corp", location_text="Bengaluru, India", retrieved_at=datetime.now(UTC))


def _state(target: int) -> dict:
    return {
        "normalized_request": NormalizedHiringRequest(role="Data Analyst", location="Bengaluru, India", target_postings=target),
        "search_plan": SearchPlan(title_variants=("Data Analyst", "Business Data Analyst"), country="in", location_scope="Bengaluru, India", date_range_days=90, target_postings=target, filters={"work_mode": "remote"}),
        "target_postings": target,
        "retry_count": 0,
        "run_notes": [],
    }


def test_exhausted_retries_continue_to_analysis_with_limitation_note() -> None:
    calls = 0

    def fetcher(_):
        nonlocal calls
        calls += 1
        return [_posting()]

    result = build_search_quality_graph(fetcher).invoke(_state(target=2))
    assert calls == 3
    assert result["retry_count"] == 2
    assert result["status"] == RunStatus.ANALYZING
    assert "Low sample size" in result["run_notes"][-1]


def test_sufficient_first_fetch_does_not_broaden() -> None:
    calls = 0

    def fetcher(_):
        nonlocal calls
        calls += 1
        return [_posting()]

    result = build_search_quality_graph(fetcher).invoke(_state(target=1))
    assert calls == 1
    assert result["retry_count"] == 0
    assert result["status"] == RunStatus.ANALYZING
