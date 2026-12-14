"""Deterministic, traceable market metrics from normalized postings."""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime
from math import floor
from typing import Iterable

from pydantic import BaseModel, ConfigDict

from app.schemas import (
    CompensationSummary,
    Confidence,
    EmployerCount,
    JobPostingNormalized,
    NormalizedHiringRequest,
    RecencyBuckets,
    SalaryPeriod,
    SalaryStatistics,
    SkillFinding,
)

SKILL_ALIASES = {
    "postgres": "postgresql",
    "postgresql": "postgresql",
    "mysql": "mysql",
    "mongodb": "mongodb",
    "redis": "redis",
    "python": "python",
    "sql": "sql",
    "r": "r",
    "sas": "sas",
    "excel": "excel",
    "ms excel": "excel",
    "power bi": "power bi",
    "powerbi": "power bi",
    "tableau": "tableau",
    "looker": "looker",
    "snowflake": "snowflake",
    "databricks": "databricks",
    "spark": "spark",
    "pyspark": "spark",
    "airflow": "airflow",
    "dbt": "dbt",
    "etl": "etl",
    "kafka": "kafka",
    "pandas": "pandas",
    "numpy": "numpy",
    "machine learning": "machine learning",
    "ml": "machine learning",
    "data modeling": "data modeling",
    "data visualization": "data visualization",
    "business intelligence": "business intelligence",
    "statistics": "statistics",
    "aws": "aws",
    "azure": "azure",
    "google cloud": "google cloud",
    "gcp": "google cloud",
    "java": "java",
    "javascript": "javascript",
    "js": "javascript",
    "typescript": "typescript",
    "ts": "typescript",
    "react": "react",
    "reactjs": "react",
    "node.js": "node.js",
    "nodejs": "node.js",
    "fastapi": "fastapi",
    "django": "django",
    "docker": "docker",
    "kubernetes": "kubernetes",
    "k8s": "kubernetes",
    "terraform": "terraform",
    "git": "git",
    "ci/cd": "ci/cd",
}

_SKILL_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"), normalized)
    for alias, normalized in SKILL_ALIASES.items()
)


class BatchJob(BaseModel):
    model_config = ConfigDict(frozen=True)
    batch_id: str
    posting_ids: tuple[str, ...]
    postings: tuple[JobPostingNormalized, ...]


class BatchResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    batch_id: str
    posting_ids: tuple[str, ...]
    status: str
    output: dict[str, object] | None = None
    error: str | None = None


def linear_quantile(values: list[float], quantile: float) -> float:
    if not values:
        raise ValueError("quantile requires at least one value")
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = floor(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def confidence_for(*, support_count: int, usable_coverage: float) -> Confidence:
    if support_count >= 50 and usable_coverage >= 0.70:
        return Confidence.HIGH
    if support_count < 15 or usable_coverage < 0.40:
        return Confidence.LOW
    return Confidence.MEDIUM


def analyze_compensation(
    postings: Iterable[JobPostingNormalized], request: NormalizedHiringRequest
) -> CompensationSummary:
    posting_list = list(postings)
    groups: dict[tuple[str, SalaryPeriod], list[tuple[float, float]]] = {}
    excluded: list[str] = []
    for posting in posting_list:
        identifier = posting.source_job_id or posting.title
        if posting.salary_is_predicted:
            excluded.append(f"{identifier}: predicted salary excluded from employer-disclosed statistics")
            continue
        if posting.salary_min is None or posting.salary_max is None:
            if posting.salary_min is not None or posting.salary_max is not None:
                excluded.append(f"{identifier}: incomplete salary range excluded from midpoint statistics")
            continue
        if not posting.salary_currency or posting.salary_period is SalaryPeriod.UNKNOWN:
            excluded.append(f"{identifier}: salary currency or period is not defensible")
            continue
        if request.currency and posting.salary_currency != request.currency:
            excluded.append(f"{identifier}: no documented FX conversion to requested currency")
            continue
        key = (posting.salary_currency, posting.salary_period)
        groups.setdefault(key, []).append((posting.salary_min, posting.salary_max))

    summaries: list[SalaryStatistics] = []
    for (currency, period), ranges in sorted(groups.items()):
        midpoints = [(minimum + maximum) / 2 for minimum, maximum in ranges]
        summaries.append(
            SalaryStatistics(
                currency=currency,
                period=period,
                minimum=min(minimum for minimum, _ in ranges),
                maximum=max(maximum for _, maximum in ranges),
                median=linear_quantile(midpoints, 0.5),
                p25=linear_quantile(midpoints, 0.25),
                p75=linear_quantile(midpoints, 0.75),
                disclosure_rate=len(ranges) / len(posting_list) if posting_list else 0,
                sample_count=len(ranges),
                predicted_salary_count=sum(1 for posting in posting_list if posting.salary_is_predicted),
                methodology="Employer-disclosed ranges only; median and percentiles use range midpoints with linear interpolation. Minimum is the lowest lower bound; maximum is the highest upper bound.",
            )
        )
    return CompensationSummary(salary_groups=tuple(summaries), excluded_observations=tuple(excluded))


def analyze_skills(postings: Iterable[JobPostingNormalized]) -> tuple[SkillFinding, ...]:
    posting_list = list(postings)
    counts: Counter[str] = Counter()
    for posting in posting_list:
        text = f"{posting.title} {posting.description_text or ''}".casefold()
        found = {normalized for pattern, normalized in _SKILL_PATTERNS if pattern.search(text)}
        counts.update(found)
    denominator = len(posting_list)
    return tuple(
        SkillFinding(
            name=name,
            posting_count=count,
            denominator=denominator,
            confidence=confidence_for(support_count=count, usable_coverage=count / denominator if denominator else 0),
        )
        for name, count in counts.most_common()
    )


def analyze_employers(postings: Iterable[JobPostingNormalized], limit: int = 10) -> tuple[EmployerCount, ...]:
    counts = Counter(posting.employer for posting in postings if posting.employer)
    return tuple(EmployerCount(name=name, posting_count=count) for name, count in counts.most_common(limit))


def analyze_recency(postings: Iterable[JobPostingNormalized], *, now: datetime | None = None) -> RecencyBuckets:
    now = now or datetime.now(UTC)
    buckets = {"days_0_30": 0, "days_31_60": 0, "days_61_90": 0, "older_than_90": 0, "missing_date": 0}
    for posting in postings:
        if not posting.posted_at:
            buckets["missing_date"] += 1
            continue
        age = (now - posting.posted_at.astimezone(UTC)).days
        if age <= 30:
            buckets["days_0_30"] += 1
        elif age <= 60:
            buckets["days_31_60"] += 1
        elif age <= 90:
            buckets["days_61_90"] += 1
        else:
            buckets["older_than_90"] += 1
    return RecencyBuckets(**buckets)


def split_into_batches(postings: Iterable[JobPostingNormalized], batch_size: int = 200) -> tuple[BatchJob, ...]:
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    posting_list = list(postings)
    batches: list[BatchJob] = []
    for offset in range(0, len(posting_list), batch_size):
        batch_postings = posting_list[offset : offset + batch_size]
        batches.append(
            BatchJob(
                batch_id=f"batch-{len(batches) + 1:03d}",
                posting_ids=tuple(posting.source_job_id or f"index-{offset + index}" for index, posting in enumerate(batch_postings)),
                postings=tuple(batch_postings),
            )
        )
    return tuple(batches)


def merge_batch_results(results: Iterable[BatchResult]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return unique completed posting IDs and failed batch IDs without silent loss."""

    completed_ids: set[str] = set()
    failed_batches: list[str] = []
    for result in results:
        if result.status == "completed":
            completed_ids.update(result.posting_ids)
        else:
            failed_batches.append(result.batch_id)
    return tuple(sorted(completed_ids)), tuple(failed_batches)
