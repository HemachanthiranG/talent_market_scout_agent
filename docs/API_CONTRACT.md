# API Contract

Base path: `/api`.

## POST /research
Request:
```json
{
  "role": "Data Analyst",
  "location": "Bengaluru, India",
  "seniority": null,
  "work_mode": "any",
  "currency": "INR",
  "target_postings": 100,
  "date_range_days": 90
}
```
Response: run_id, status, pending_interaction (nullable), current_stage, created_at.

## GET /research/{run_id}
Returns authorized run status, stage, pending interaction, counts and timestamps. Do not expose checkpoint internals or secrets.

## POST /research/{run_id}/clarify
Request:
```json
{
  "answers": {
    "q1": "Software",
    "q2": "Austin"
  }
}
```
Backend validates against pending question schema and resumes with `Command(resume=...)` on the stored thread ID.

## POST /research/{run_id}/approve-plan
Request:
```json
{
  "decision": "approve",
  "edits": null
}
```
decision: approve | edit | cancel. If edit, edits must be schema-validated.

## POST /research/{run_id}/cancel
Marks run cancelled. Ensure graph does not continue.

## GET /research/{run_id}/report
Returns validated JSON and Markdown or a clear not-ready response.

## GET /research/{run_id}/events
Returns persisted run events for progress UI. Polling is acceptable for MVP; SSE only if deployment supports it reliably.

## GET /health
Returns service health and dependency readiness without leaking connection details.

## Error shape
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "A required answer is missing.",
    "retryable": false,
    "run_id": "..."
  }
}
```

Security:
- authenticate/authorize each run when auth is enabled;
- never trust a client-provided thread ID;
- resolve thread ID from authorized run record;
- restrict CORS to frontend origin;
- validate payload sizes and types.
