# Graph and Human-in-the-Loop Specification

## State design
Use typed state with:
- execution: run_id, thread_id, status, created_at, updated_at
- input: original_request, normalized_request, validation
- HITL: clarification object, clarification_round, search_plan, plan_approval
- retrieval: search_tool_calls, raw_postings, normalized_postings, unique_postings, relevant_postings, retry_count
- analysis: batches, batch_results, market_metrics, analysis_results
- output: final_brief, report_markdown
- audit: run_notes, errors, assumptions, excluded_records

Keep original user input immutable. Avoid mutable shared defaults. Use reducers only for fields that genuinely accumulate.

## Graph outline
START
→ intake_node
→ normalize_request_node
→ assess_clarity_node
→ conditional route:
  - clarify → clarification_node (interrupt) → apply_answers_node → validate_answers route → clarification again or search_plan_node
  - skip → apply_request_defaults_node → search_plan_node
→ optional approval_node (interrupt)
→ fetch_jobs_node (model tool calling)
→ normalize_dedupe_filter_node
→ assess_sufficiency_node
→ conditional route:
  - insufficient and retry_count < 2 → broaden_search_node → fetch_jobs_node
  - sufficient OR retries exhausted → analysis batching
→ batch_analysis_node
→ merge_analysis_node
→ calculate_metrics_node
→ report_node
→ validate_report_node
→ persist_report_node
→ END

## Interrupt correctness
- Compile graph with checkpointer.
- Set stable `configurable.thread_id` for every run.
- On interrupt, persist run status and pending interaction to application database.
- Return pending interaction to UI; do not wait for the user in the same HTTP request.
- On answer submission, authorize run, load thread ID, invoke graph with `Command(resume=payload)` using same thread ID.
- LangGraph resumes at the interrupt. Code in the interrupted node before `interrupt()` can execute again; make it idempotent and side-effect safe.
- Store an interaction audit record separately.
- A user cannot resume another user's run.

## Clarification round policy
- Maximum 2 rounds.
- Each round 1–3 questions.
- Reject invalid enum/choice/number answers.
- If a required concept remains unresolved after round 2, stop with a clear request-edit action. Never guess.

## Search retry policy
- Initial fetch plus at most 2 broadening retries.
- Increment retry_count only when starting a broadened attempt.
- Every retry adds a reason and changed parameters to run_notes.
- On exhaustion, continue with the available relevant postings and mark evidence thin.
- No hidden third retry in an HTTP client or model loop. Transport retries must be separately bounded and small.

## Search approval policy
Separate interrupt from clarification:
- approve: proceed;
- edit: validate changed plan and re-present if invalid;
- cancel: mark cancelled and stop.
Keep plan version and approval record.

## Suggested conditional route functions
- route_after_clarity(state) -> `clarify` or `plan`
- route_after_answer_validation(state) -> `clarify` or `plan`
- route_after_plan_approval(state) -> `fetch`, `edit_plan`, or `cancel`
- route_after_sufficiency(state) -> `broaden` or `analyze`

## State transitions
draft → clarifying → planning → awaiting_approval → fetching → retrying (optional) → analyzing → generating_report → completed.
Terminal alternatives: failed, cancelled. Persist transitions.
