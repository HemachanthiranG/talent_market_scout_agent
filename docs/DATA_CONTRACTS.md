# Data Contracts and Calculation Rules

## HiringRequest
- role: non-empty string
- location: non-empty string
- seniority: optional enum/string
- experience_min / experience_max: optional non-negative numbers; min <= max
- work_mode: remote | hybrid | onsite | any
- employment_type: full_time | part_time | contract | temporary | internship | any
- currency: ISO 4217 code if known
- salary_period: hourly | daily | weekly | monthly | annual | unknown
- target_postings: bounded positive integer (configurable default 100)
- date_range_days: bounded positive integer (configurable default 90)
- additional_context: optional bounded text

## ClarificationQuestion
- id: stable string
- field: normalized request field
- question: user-facing question
- reason: why answer changes research
- answer_type: single_choice | multi_choice | text | number | boolean
- options: list (required for choice types)
- required: boolean

## JobPostingNormalized
- source: provider name
- source_job_id: provider ID if available
- title
- employer
- location_text
- description_text / snippet
- canonical_url
- posted_at (timezone-aware when available)
- salary_min / salary_max
- salary_currency
- salary_period
- salary_is_predicted (nullable)
- employment_type
- category
- raw_metadata (minimize / redact)
- retrieved_at
- relevance_score or deterministic match flags
- exclusion_reason (if excluded)

## Deduplication
First key: provider + provider job ID.
Fallback fingerprint: normalized title + normalized employer + normalized location + canonical URL where available. Retain all source provenance. Avoid merging separate jobs solely because employer/title match.

## Salary calculations
- Only aggregate comparable observations after currency and period normalization.
- Report currency and period with every salary statistic.
- Do not mix hourly/monthly/annual.
- Currency conversion requires a documented external FX source, rate and effective date; absent this, group by currency or exclude from target-currency aggregate.
- Salary disclosure coverage = postings with usable employer-disclosed salary / relevant unique postings. Predicted pay is reported separately.
- Report count used for each statistic.
- Percentiles use a documented method (e.g. NumPy linear quantile); record it.
- If no valid salary observations, salary stats are null and report says unavailable, not zero.
- Preserve lower/upper ranges as observations; do not turn each posting range into fake exact salary. Document whether calculations use range midpoints or lower/upper distributions. Prefer calculate midpoint distribution for summary median and separately report min lower-bound / max upper-bound; label methodology.

## Skills
- One posting contributes at most 1 count to a normalized skill.
- Maintain alias map, e.g. postgres -> postgresql.
- Preserve raw term and normalized term.
- Report counts and denominator.
- LLM can suggest aliases, but deterministic reviewed map is applied in production.

## Batch analysis
- More than 200 relevant postings must be split into batches.
- Batch IDs and posting IDs are recorded.
- Merging uses unique posting IDs; avoid duplicate counts.
- Partial batch failures reduce coverage and confidence; disclose.

## Confidence
Document numeric thresholds before release. Suggested starting rule (configurable):
- High: >= 50 supporting postings and >= 70% usable coverage for the metric.
- Medium: 15–49 supporting postings OR mixed evidence / moderate coverage.
- Low: < 15 supporting postings OR < 40% usable coverage.
These are proposed product thresholds, not specified by the assessment. Validate and justify them in the write-up.

## Report Pydantic schema (conceptual)
MarketBrief:
- schema_version
- run_id
- generated_at
- role
- location
- summary (2–3 sentences)
- demand: total_relevant_postings, recency_buckets, top_employers
- compensation: currency, period, min, max, median, p25, p75, disclosure_rate, sample_count, predicted_salary_count, methodology
- skills: [{name, posting_count, denominator, confidence}]
- insights: [{text, confidence, posting_count, evidence_posting_ids, caveat}]
- recommendations: suggested_title, salary_band (nullable), top_skills
- hiring_outlook: enum Favourable | Competitive | Hard to fill; reason; confidence
- run_notes: questions, answers, assumptions, retries, exclusions, limitations, errors
- evidence: source IDs, URLs, retrieved timestamp

All report numbers must be derived from stored posting records and Python calculations. LLM prose may explain but cannot invent metrics.
