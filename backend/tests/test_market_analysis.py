from datetime import UTC, datetime

from app.schemas import JobPostingNormalized, NormalizedHiringRequest, SalaryPeriod
from app.services.market_analysis import analyze_compensation, analyze_skills, merge_batch_results, split_into_batches, BatchResult


def _posting(identifier: str, description: str, minimum: float | None = None, maximum: float | None = None, predicted: bool | None = False) -> JobPostingNormalized:
    return JobPostingNormalized(source="synthetic-test", source_job_id=identifier, title="Data Analyst", employer="Acme Corp", location_text="Bengaluru", description_text=description, salary_min=minimum, salary_max=maximum, salary_currency="INR" if minimum is not None else None, salary_period=SalaryPeriod.ANNUAL if minimum is not None else SalaryPeriod.UNKNOWN, salary_is_predicted=predicted, retrieved_at=datetime.now(UTC))


def test_salary_statistics_use_only_defensible_employer_disclosed_ranges() -> None:
    postings = [_posting("a", "Python", 100, 200), _posting("b", "SQL", 200, 400), _posting("c", "Python", 1, 2, predicted=True), _posting("d", "SQL", 20, None)]
    result = analyze_compensation(postings, NormalizedHiringRequest(role="Data Analyst", location="Bengaluru", currency="INR"))
    group = result.salary_groups[0]
    assert (group.minimum, group.maximum, group.median, group.p25, group.p75, group.sample_count) == (100, 400, 225, 187.5, 262.5, 2)
    assert group.predicted_salary_count == 1
    assert len(result.excluded_observations) == 2


def test_skill_aliases_count_once_per_posting() -> None:
    skills = analyze_skills([_posting("a", "Postgres, PostgreSQL, Python"), _posting("b", "PostgreSQL and SQL")])
    counts = {skill.name: skill.posting_count for skill in skills}
    assert counts["postgresql"] == 2
    assert counts["python"] == 1


def test_expanded_skill_aliases_respect_word_boundaries() -> None:
    skills = analyze_skills([_posting("a", "PowerBI, R, SAS, and digital research")])
    counts = {skill.name: skill.posting_count for skill in skills}
    assert counts["power bi"] == 1
    assert counts["r"] == 1
    assert counts["sas"] == 1
    assert "git" not in counts


def test_more_than_200_postings_split_and_merge_without_duplicate_ids() -> None:
    postings = [_posting(str(index), "SQL") for index in range(201)]
    batches = split_into_batches(postings)
    assert [len(batch.postings) for batch in batches] == [200, 1]
    completed, failed = merge_batch_results([BatchResult(batch_id="batch-001", posting_ids=("1", "2"), status="completed"), BatchResult(batch_id="batch-002", posting_ids=("2", "3"), status="completed"), BatchResult(batch_id="batch-003", posting_ids=("4",), status="failed", error="timeout")])
    assert completed == ("1", "2", "3")
    assert failed == ("batch-003",)
