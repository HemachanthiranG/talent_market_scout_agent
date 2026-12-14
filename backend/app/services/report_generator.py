"""Build and export the validated report without text parsing or invented metrics."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Iterable

from app.schemas import (
    Confidence,
    DemandSummary,
    EvidenceItem,
    HiringOutlook,
    HiringOutlookLabel,
    Insight,
    JobPostingNormalized,
    MarketBrief,
    NormalizedHiringRequest,
    Recommendations,
    RunNotes,
)
from app.services.market_analysis import (
    analyze_compensation,
    analyze_employers,
    analyze_recency,
    analyze_skills,
    confidence_for,
)


def build_market_brief(
    *,
    run_id: str,
    request: NormalizedHiringRequest,
    postings: Iterable[JobPostingNormalized],
    retrieved_count: int,
    unique_count: int,
    retries: int,
    questions_and_answers: tuple[dict, ...] = (),
    assumptions: tuple[str, ...] = (),
    errors: tuple[str, ...] = (),
    failed_batch_ids: tuple[str, ...] = (),
    now: datetime | None = None,
) -> MarketBrief:
    postings = tuple(postings)
    compensation = analyze_compensation(postings, request)
    skills = analyze_skills(postings)
    employers = analyze_employers(postings)
    recency = analyze_recency(postings, now=now)
    evidence = tuple(
        EvidenceItem(source_job_id=posting.source_job_id, canonical_url=posting.canonical_url, retrieved_at=posting.retrieved_at)
        for posting in postings
        if posting.source_job_id
    )
    top_skills = tuple(skill.name for skill in skills[:5])
    salary_band = None
    if compensation.salary_groups:
        group = compensation.salary_groups[0]
        salary_band = f"{group.currency} {group.minimum:g}–{group.maximum:g} per {group.period.value}"
    support_count = len(postings)
    support_confidence = confidence_for(support_count=support_count, usable_coverage=1)
    insights: list[Insight] = []
    if skills:
        top_skill = skills[0]
        insights.append(Insight(text=f"{top_skill.name} appears in {top_skill.posting_count} of {top_skill.denominator} relevant postings.", confidence=top_skill.confidence, posting_count=top_skill.posting_count, evidence_posting_ids=tuple(item.source_job_id for item in evidence[:top_skill.posting_count]), caveat=None))
    if employers:
        top_employer = employers[0]
        insights.append(Insight(text=f"{top_employer.name} accounts for {top_employer.posting_count} retrieved relevant postings.", confidence=confidence_for(support_count=top_employer.posting_count, usable_coverage=1), posting_count=top_employer.posting_count, evidence_posting_ids=tuple(item.source_job_id for item in evidence[:top_employer.posting_count]), caveat="Counts reflect the selected source/API, not all vacancies."))
    limitations = ["Counts describe postings retrieved from the selected source/API, not all labour-market vacancies."]
    if len(postings) < request.target_postings:
        limitations.append("Sample size is below the requested target; affected insights are directional.")
    if not compensation.salary_groups:
        limitations.append("No defensible employer-disclosed salary group was available.")
    if failed_batch_ids:
        limitations.append(f"Partial analysis coverage: failed batches were {', '.join(failed_batch_ids)}; affected insight confidence is reduced.")
    outlook_confidence = confidence_for(support_count=support_count, usable_coverage=1)
    outlook = HiringOutlook(label=HiringOutlookLabel.COMPETITIVE, reason="Directional only: job-posting evidence describes observed demand but does not establish a true talent supply-demand ratio.", confidence=outlook_confidence)
    return MarketBrief(
        schema_version="1.0",
        run_id=run_id,
        generated_at=now or datetime.now(UTC),
        role=request.role,
        location=request.location,
        summary=(f"The selected source returned {len(postings)} relevant {request.role} postings for {request.location}.", f"Findings are evidence-backed from retrieved postings and should be interpreted with the stated source and sample limitations."),
        demand=DemandSummary(total_relevant_postings=len(postings), recency_buckets=recency, top_employers=employers),
        compensation=compensation,
        skills=skills,
        insights=tuple(insights),
        recommendations=Recommendations(suggested_title=request.role, salary_band=salary_band, top_skills=top_skills),
        hiring_outlook=outlook,
        run_notes=RunNotes(questions_and_answers=questions_and_answers, postings_retrieved=retrieved_count, postings_unique=unique_count, postings_relevant=len(postings), postings_analysed=len(postings), retries=retries, assumptions=assumptions, exclusions=compensation.excluded_observations, limitations=tuple(limitations), errors=errors + tuple(f"batch_failed:{batch_id}" for batch_id in failed_batch_ids)),
        methodology="Python calculated recency, employer, salary, and skill metrics from stored normalized postings. Salary percentiles use linear interpolation over defensible range midpoints.",
        data_source="Adzuna Jobs API postings retrieved for this run.",
        evidence=evidence,
    )


def export_brief_json(brief: MarketBrief) -> str:
    return json.dumps(brief.model_dump(mode="json"), indent=2, ensure_ascii=False)


def export_brief_markdown(brief: MarketBrief) -> str:
    lines = [f"# Talent Market Brief: {brief.role}", "", f"Location: {brief.location}", "", *brief.summary, "", "## Demand", f"Relevant postings: {brief.demand.total_relevant_postings}"]
    lines.extend(f"- {employer.name}: {employer.posting_count}" for employer in brief.demand.top_employers)
    lines.extend(["", "## Skills"])
    lines.extend(f"- {skill.name}: {skill.posting_count}/{skill.denominator} ({skill.confidence.value})" for skill in brief.skills)
    lines.extend(["", "## Compensation"])
    lines.extend(f"- {group.currency} {group.minimum:g}–{group.maximum:g} {group.period.value}; sample {group.sample_count}; disclosure {group.disclosure_rate:.0%}" for group in brief.compensation.salary_groups)
    if not brief.compensation.salary_groups:
        lines.append("- Unavailable")
    lines.extend(["", "## Hiring outlook", f"{brief.hiring_outlook.label.value}: {brief.hiring_outlook.reason}", "", "## Limitations"])
    lines.extend(f"- {limitation}" for limitation in brief.run_notes.limitations)
    return "\n".join(lines) + "\n"
