# Product Requirements — Talent Market Scout

## 1. Product purpose
Convert a hiring request into an evidence-backed, concise talent market brief that a Customer Success Manager can discuss with a client.

## 2. User journey
1. User starts research.
2. User enters role and location plus optional constraints.
3. Agent normalizes and validates.
4. Agent either skips clarification or pauses for 1–3 questions.
5. Agent plans search titles, geography, dates and target count.
6. Optional human approval/edit pause.
7. Agent uses model-directed LangChain tool calling to retrieve public job postings.
8. Agent normalizes, filters and deduplicates.
9. If results are below target, agent broadens at most twice.
10. Agent batches analysis when more than 200 postings.
11. Python calculates metrics; Gemini interprets text and writes narrative.
12. Pydantic validates final report.
13. Persist JSON and Markdown and display report.

## 3. Request fields
Required: role, location.
Optional: seniority, experience_min, experience_max, work_mode, employment_type, currency, salary_period, target_postings, date_range_days, additional_context.

Proposed configurable defaults: target_postings=100, date_range_days=90, seniority=all, work_mode=any, employment_type=any. Do not silently invent salary currency or period.

## 4. Clarification UX
Ask only questions that materially affect relevance or interpretation. Ask 1–3 questions at a time. Examples:
- “Engineer” → ask specialization.
- “Texas” → ask city or whole state.
- “Data Analyst, Bengaluru” → generally clear; skip clarification.
Missing optional fields should usually use transparent defaults, not force a question.

Question schema fields: id, field, question, reason, answer_type, options, required.
Answer types: single_choice, multi_choice, text, number, boolean.
Maximum clarification rounds: 2; then return actionable validation state, not guessed data.

## 5. Search plan UX
Show title variants, location scope, date range, target count and filters. User may approve, edit or cancel. This is a recommended feature after mandatory clarification is complete.

## 6. Market brief
Required:
- Summary (2–3 sentences).
- Insights; every insight has confidence (High/Medium/Low) and supporting posting count.
- Recommendations: suggested job title, evidence-supported salary band, top skills for JD.
- Hiring outlook exactly one of Favourable / Competitive / Hard to fill, with one-line reason.
- Run notes: questions/answers, postings retrieved/unique/relevant/analysed, assumptions, retries, limitations.
- Salary: min/max/median/P25/P75 where data supports it, target currency and period, disclosure coverage and salary sample size.
- Skills: normalized skill names and posting counts.
- Demand: posting recency and top employers.
- Evidence: source posting IDs and URLs.

## 7. Hiring outlook definitions
- Favourable: plenty of talent relative to demand; standard pay is competitive.
- Competitive: many employers chasing same profile; pay and ad quality matter.
- Hard to fill: scarce talent or high demand; expect longer time-to-hire or premium pay.
These are directional labels inferred from observed job-posting evidence, not proven supply-demand ratios.

## 8. Confidence definitions
- High: strong, consistent evidence across many postings; safe to share.
- Medium: partial or mixed evidence; share with caveat.
- Low: thin evidence; directional only.
Thresholds must be documented and confidence should depend on evidence coverage and sample size, not model confidence.

## 9. Screens
- Dashboard
- Hiring request form
- Clarification workspace
- Search-plan approval
- Execution progress
- Market brief with Overview / Salary / Skills / Employers / Evidence / Run Details
- Optional research history

## 10. Out of scope for first version
- Full ATS/CRM integration.
- Paid labour-market intelligence datasets as the core.
- Autonomous outreach or candidate contact.
- Long-term user preference memory unless mandatory workflow is stable.
