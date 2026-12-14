from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.schemas import HiringOutlookLabel, JobPostingNormalized, MarketBrief, NormalizedHiringRequest, SalaryPeriod
from app.services.report_generator import build_market_brief, export_brief_json, export_brief_markdown


def _posting() -> JobPostingNormalized:
    return JobPostingNormalized(source="synthetic-test", source_job_id="post-1", title="Data Analyst", employer="Acme Corp", location_text="Bengaluru", description_text="Python, SQL, PostgreSQL", salary_min=100, salary_max=200, salary_currency="INR", salary_period=SalaryPeriod.ANNUAL, retrieved_at=datetime.now(UTC))


def test_report_is_pydantic_validated_and_exports_share_metrics() -> None:
    brief = build_market_brief(run_id="run-1", request=NormalizedHiringRequest(role="Data Analyst", location="Bengaluru"), postings=[_posting()], retrieved_count=1, unique_count=1, retries=0, now=datetime(2026, 1, 1, tzinfo=UTC))
    assert brief.hiring_outlook.label is HiringOutlookLabel.COMPETITIVE
    payload = export_brief_json(brief)
    markdown = export_brief_markdown(brief)
    assert '"total_relevant_postings": 1' in payload
    assert "Relevant postings: 1" in markdown
    assert "INR 100–200 annual; sample 1" in markdown


def test_market_brief_rejects_invalid_hiring_outlook_label() -> None:
    brief = build_market_brief(run_id="run-1", request=NormalizedHiringRequest(role="Data Analyst", location="Bengaluru"), postings=[_posting()], retrieved_count=1, unique_count=1, retries=0)
    with pytest.raises(ValidationError):
        MarketBrief.model_validate(brief.model_dump() | {"hiring_outlook": {"label": "Unknown", "reason": "x", "confidence": "Low"}})


def test_partial_batch_failure_is_disclosed_in_validated_run_notes() -> None:
    brief = build_market_brief(run_id="run-1", request=NormalizedHiringRequest(role="Data Analyst", location="Bengaluru"), postings=[_posting()], retrieved_count=1, unique_count=1, retries=0, failed_batch_ids=("batch-002",))
    assert "batch_failed:batch-002" in brief.run_notes.errors
    assert "Partial analysis coverage" in brief.run_notes.limitations[-1]
