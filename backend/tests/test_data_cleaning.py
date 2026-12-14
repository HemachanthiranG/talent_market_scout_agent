from datetime import UTC, datetime, timedelta

from app.schemas import JobPostingNormalized, NormalizedHiringRequest
from app.services.data_cleaning import deduplicate_postings, filter_relevant_postings


def _posting(*, source_id: str | None, title: str = "Data Analyst", location: str = "Bengaluru, India", posted_at: datetime | None = None) -> JobPostingNormalized:
    return JobPostingNormalized(source="adzuna", source_job_id=source_id, title=title, employer="Acme Corp", location_text=location, canonical_url="https://example.com/job", posted_at=posted_at, retrieved_at=datetime.now(UTC))


def test_deduplication_prefers_provider_id_then_fallback_fingerprint() -> None:
    first = _posting(source_id="same")
    duplicate = _posting(source_id="same", title="Different provider title")
    fallback_a = _posting(source_id=None)
    fallback_b = _posting(source_id=None)
    outcome = deduplicate_postings([first, duplicate, fallback_a, fallback_b])
    assert len(outcome.unique_postings) == 2
    assert outcome.duplicate_count == 2
    assert outcome.provenance["provider:adzuna:same"] == ("same", "same")


def test_relevance_keeps_unknown_dates_and_records_exclusion_reasons() -> None:
    now = datetime(2026, 1, 10, tzinfo=UTC)
    outcome = filter_relevant_postings(
        [
            _posting(source_id="current", posted_at=None),
            _posting(source_id="wrong-role", title="Marketing Manager", posted_at=now),
            _posting(source_id="old", posted_at=now - timedelta(days=91)),
            _posting(source_id="wrong-location", location="Mumbai, India", posted_at=now),
        ],
        NormalizedHiringRequest(role="Data Analyst", location="Bengaluru, India", date_range_days=90),
        now=now,
    )
    assert [posting.source_job_id for posting in outcome.relevant_postings] == ["current"]
    assert {posting.exclusion_reason for posting in outcome.excluded_postings} == {"role_not_matched", "outside_date_range", "location_not_matched"}
