from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.schemas import AnswerType, ClarificationOption, ClarificationQuestion, HiringRequest, JobPostingNormalized, NormalizedHiringRequest, SalaryPeriod


def test_normalized_request_applies_only_documented_defaults() -> None:
    original = HiringRequest(role="Data Analyst", location="Bengaluru, India")
    normalized = NormalizedHiringRequest(**original.model_dump())
    assert original.target_postings is None
    assert normalized.target_postings == 100
    assert normalized.date_range_days == 90
    assert normalized.currency is None
    assert normalized.salary_period is None


def test_request_rejects_invalid_experience_range() -> None:
    with pytest.raises(ValidationError, match="experience_min"):
        HiringRequest(role="Data Analyst", location="Bengaluru", experience_min=5, experience_max=2)


def test_choice_question_requires_options() -> None:
    with pytest.raises(ValidationError, match="choice questions require options"):
        ClarificationQuestion(id="specialism", field="role", question="Which engineering specialty?", reason="The role is ambiguous.", answer_type=AnswerType.SINGLE_CHOICE, required=True)


def test_text_question_rejects_options() -> None:
    with pytest.raises(ValidationError, match="only choice questions"):
        ClarificationQuestion(id="details", field="additional_context", question="Share the context.", reason="It affects relevance.", answer_type=AnswerType.TEXT, options=(ClarificationOption(value="x", label="X"),), required=False)


def test_posting_rejects_inverted_salary_range() -> None:
    with pytest.raises(ValidationError, match="salary_min"):
        JobPostingNormalized(source="adzuna", source_job_id="job-1", title="Data Analyst", location_text="Bengaluru", salary_min=100, salary_max=99, salary_period=SalaryPeriod.ANNUAL, retrieved_at=datetime.now(UTC))
