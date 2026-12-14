"""Pydantic contracts for requests, evidence, and validated reports."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

NonEmptyText = Annotated[str, Field(min_length=1)]


class WorkMode(StrEnum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    ANY = "any"


class EmploymentType(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    TEMPORARY = "temporary"
    INTERNSHIP = "internship"
    ANY = "any"


class SalaryPeriod(StrEnum):
    HOURLY = "hourly"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    ANNUAL = "annual"
    UNKNOWN = "unknown"


class AnswerType(StrEnum):
    SINGLE_CHOICE = "single_choice"
    MULTI_CHOICE = "multi_choice"
    TEXT = "text"
    NUMBER = "number"
    BOOLEAN = "boolean"


class Confidence(StrEnum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class HiringOutlookLabel(StrEnum):
    FAVOURABLE = "Favourable"
    COMPETITIVE = "Competitive"
    HARD_TO_FILL = "Hard to fill"


class RunStatus(StrEnum):
    DRAFT = "draft"
    CLARIFYING = "clarifying"
    PLANNING = "planning"
    AWAITING_APPROVAL = "awaiting_approval"
    FETCHING = "fetching"
    RETRYING = "retrying"
    ANALYZING = "analyzing"
    GENERATING_REPORT = "generating_report"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SearchPlanDecision(StrEnum):
    APPROVE = "approve"
    EDIT = "edit"
    CANCEL = "cancel"


class HiringRequest(BaseModel):
    """Immutable user-submitted hiring request before normalization."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True, extra="forbid")
    role: NonEmptyText
    location: NonEmptyText
    seniority: str | None = None
    experience_min: Annotated[float | None, Field(ge=0)] = None
    experience_max: Annotated[float | None, Field(ge=0)] = None
    work_mode: WorkMode | None = None
    employment_type: EmploymentType | None = None
    currency: Annotated[str | None, Field(pattern=r"^[A-Z]{3}$")] = None
    salary_period: SalaryPeriod | None = None
    target_postings: Annotated[int | None, Field(gt=0)] = None
    date_range_days: Annotated[int | None, Field(gt=0)] = None
    additional_context: str | None = None

    @model_validator(mode="after")
    def validate_experience_range(self) -> "HiringRequest":
        if self.experience_min is not None and self.experience_max is not None and self.experience_min > self.experience_max:
            raise ValueError("experience_min must be less than or equal to experience_max")
        return self


class NormalizedHiringRequest(HiringRequest):
    """Request after applying only documented transparent defaults."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True, extra="forbid")
    seniority: str = "all"
    work_mode: WorkMode = WorkMode.ANY
    employment_type: EmploymentType = EmploymentType.ANY
    target_postings: Annotated[int, Field(gt=0)] = 100
    date_range_days: Annotated[int, Field(gt=0)] = 90

    @model_validator(mode="before")
    @classmethod
    def apply_documented_defaults(cls, value: Any) -> Any:
        """Replace only absent or explicit-null optional inputs with documented defaults."""

        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        for field, default in {
            "seniority": "all",
            "work_mode": WorkMode.ANY,
            "employment_type": EmploymentType.ANY,
            "target_postings": 100,
            "date_range_days": 90,
        }.items():
            if normalized.get(field) is None:
                normalized[field] = default
        return normalized


class ClarificationOption(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    value: NonEmptyText
    label: NonEmptyText


class ClarificationQuestion(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: NonEmptyText
    field: NonEmptyText
    question: NonEmptyText
    reason: NonEmptyText
    answer_type: AnswerType
    options: tuple[ClarificationOption, ...] = ()
    required: bool

    @model_validator(mode="after")
    def validate_options(self) -> "ClarificationQuestion":
        choice = self.answer_type in {AnswerType.SINGLE_CHOICE, AnswerType.MULTI_CHOICE}
        if choice and not self.options:
            raise ValueError("choice questions require options")
        if not choice and self.options:
            raise ValueError("only choice questions may define options")
        return self


class ClarificationAnswerPayload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    answers: dict[str, Any]


class JobPostingNormalized(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: NonEmptyText
    source_job_id: str | None = None
    title: NonEmptyText
    employer: str | None = None
    location_text: NonEmptyText
    description_text: str | None = None
    canonical_url: HttpUrl | None = None
    posted_at: datetime | None = None
    salary_min: Annotated[float | None, Field(ge=0)] = None
    salary_max: Annotated[float | None, Field(ge=0)] = None
    salary_currency: Annotated[str | None, Field(pattern=r"^[A-Z]{3}$")] = None
    salary_period: SalaryPeriod = SalaryPeriod.UNKNOWN
    salary_is_predicted: bool | None = None
    employment_type: EmploymentType | None = None
    category: str | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)
    retrieved_at: datetime
    relevance_score: Annotated[float | None, Field(ge=0, le=1)] = None
    exclusion_reason: str | None = None

    @model_validator(mode="after")
    def validate_salary_range(self) -> "JobPostingNormalized":
        if self.salary_min is not None and self.salary_max is not None and self.salary_min > self.salary_max:
            raise ValueError("salary_min must be less than or equal to salary_max")
        return self


class SearchPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    title_variants: tuple[NonEmptyText, ...] = Field(min_length=1)
    country: Annotated[str, Field(pattern=r"^[a-z]{2}$")]
    location_scope: NonEmptyText
    date_range_days: Annotated[int, Field(gt=0)]
    target_postings: Annotated[int, Field(gt=0)]
    filters: dict[str, Any] = Field(default_factory=dict)


class SearchPlanApprovalPayload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    decision: SearchPlanDecision
    edits: SearchPlan | None = None

    @model_validator(mode="after")
    def validate_edits(self) -> "SearchPlanApprovalPayload":
        if self.decision is SearchPlanDecision.EDIT and self.edits is None:
            raise ValueError("edit decisions require schema-valid plan edits")
        if self.decision is not SearchPlanDecision.EDIT and self.edits is not None:
            raise ValueError("only edit decisions may include plan edits")
        return self


class EvidenceItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    source_job_id: NonEmptyText
    canonical_url: HttpUrl | None = None
    retrieved_at: datetime


class Insight(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    text: NonEmptyText
    confidence: Confidence
    posting_count: Annotated[int, Field(ge=0)]
    evidence_posting_ids: tuple[NonEmptyText, ...]
    caveat: str | None = None


class SalaryStatistics(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    currency: str | None = None
    period: SalaryPeriod | None = None
    minimum: float | None = None
    maximum: float | None = None
    median: float | None = None
    p25: float | None = None
    p75: float | None = None
    disclosure_rate: Annotated[float, Field(ge=0, le=1)]
    sample_count: Annotated[int, Field(ge=0)]
    predicted_salary_count: Annotated[int, Field(ge=0)]
    methodology: NonEmptyText


class HiringOutlook(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    label: HiringOutlookLabel
    reason: NonEmptyText
    confidence: Confidence


class EmployerCount(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    name: NonEmptyText
    posting_count: Annotated[int, Field(ge=0)]


class RecencyBuckets(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    days_0_30: Annotated[int, Field(ge=0)]
    days_31_60: Annotated[int, Field(ge=0)]
    days_61_90: Annotated[int, Field(ge=0)]
    older_than_90: Annotated[int, Field(ge=0)]
    missing_date: Annotated[int, Field(ge=0)]


class DemandSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    total_relevant_postings: Annotated[int, Field(ge=0)]
    recency_buckets: RecencyBuckets
    top_employers: tuple[EmployerCount, ...]


class SkillFinding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    name: NonEmptyText
    posting_count: Annotated[int, Field(ge=0)]
    denominator: Annotated[int, Field(ge=0)]
    confidence: Confidence


class CompensationSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    salary_groups: tuple[SalaryStatistics, ...]
    excluded_observations: tuple[str, ...]


class Recommendations(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    suggested_title: NonEmptyText
    salary_band: str | None = None
    top_skills: tuple[NonEmptyText, ...]


class RunNotes(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    questions_and_answers: tuple[dict[str, Any], ...]
    postings_retrieved: Annotated[int, Field(ge=0)]
    postings_unique: Annotated[int, Field(ge=0)]
    postings_relevant: Annotated[int, Field(ge=0)]
    postings_analysed: Annotated[int, Field(ge=0)]
    retries: Annotated[int, Field(ge=0)]
    assumptions: tuple[str, ...]
    exclusions: tuple[str, ...]
    limitations: tuple[str, ...]
    errors: tuple[str, ...]


class MarketBrief(BaseModel):
    """Validated canonical report; Markdown is rendered from this model."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    schema_version: NonEmptyText
    run_id: NonEmptyText
    generated_at: datetime
    role: NonEmptyText
    location: NonEmptyText
    summary: tuple[NonEmptyText, ...] = Field(min_length=2, max_length=3)
    demand: DemandSummary
    compensation: CompensationSummary
    skills: tuple[SkillFinding, ...]
    insights: tuple[Insight, ...]
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes
    methodology: NonEmptyText
    data_source: NonEmptyText
    evidence: tuple[EvidenceItem, ...]
