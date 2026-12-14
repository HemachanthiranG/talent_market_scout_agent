# Talent Market Scout Agent — Architecture & Design Write-Up

## 1. Architecture

The agent is built as a single unified LangGraph `StateGraph` (`build_research_graph` in `backend/app/agents/research_graph.py`) backed by a typed state schema (`ResearchGraphState` in `backend/app/state.py`) and strict Pydantic v2 contracts (`backend/app/schemas.py`).

```text
START
  │
  ▼
intake ─▶ normalize_request ─▶ assess_clarity
                                   │
                    ┌──────────────┴──────────────┐
              (ambiguous)                      (clear)
                    ▼                             │
          clarification [INTERRUPT 1]             │
                    │                             │
                    ▼                             │
              apply_answers ──(unresolved >2)──▶ END (FAILED)
                    │                             │
                    └──────────────┬──────────────┘
                                   ▼
                              build_plan ─▶ present_plan ─▶ approval [INTERRUPT 2]
                                                                 │
                                                                 ▼
                                                           apply_approval
                                                     ┌───────────┼───────────┐
                                                  (edit)     (approve)    (cancel)
                                                     │           │           │
                                                     ▼           ▼           ▼
                                                 approval    fetch_jobs     END (CANCELLED)
                                                                 │
                                                                 ▼
                                                     normalize_dedupe_filter
                                                        │               │
                                             (too few, <2 retries)   (enough or >=2 retries)
                                                        ▼               │
                                                 broaden_search ────────┘
                                                        │               ▼
                                                        └──────▶  analyze_market ─▶ generate_report ─▶ END
```

**Why this structure:**
- **Separation of LLM tool-use from deterministic math:** Gemini decides *how* to query the Adzuna `@tool` (`search_job_postings`) within a bounded call budget (`max_tool_calls=1` per fetch step, with a fallback Gemini model), while deduplication, relevance filtering, salary percentiles, skill counts, and confidence thresholds are computed deterministically in Python (`data_cleaning.py`, `market_analysis.py`). Every number in `MarketBrief` traces directly to stored `source_job_id`s.
- **JSON-safe state for strict checkpointing:** Postings and the final `MarketBrief` are serialized via `.model_dump(mode="json")` in state so LangGraph's strict msgpack checkpointer (`MemorySaver` in tests/dev, `PostgresSaver` in production) persists across process boundaries without serialization errors.

---

## 2. Human-in-the-Loop (HITL)

The graph implements **two explicit `interrupt()` pauses**, each keyed to a server-generated `thread_id` (`research:<user_id>:<run_id>`) stored in `ResearchRun`:

1. **Clarification Pause (`clarification` node):** Triggered only when `assess_clarity` detects a generic role (e.g., `"Engineer"`) or overly broad location (e.g., `"Texas"`). It emits JSON-safe `ClarificationQuestion` payloads and pauses. When the user submits answers via `POST /api/research/{run_id}/clarify`, `ResearchRunService.resume_clarification()` invokes `graph.invoke(Command(resume={"answers": answers}), config)`. Vague answers can re-prompt at most once (max 2 rounds) before failing cleanly.
2. **Search Plan Approval Pause (`approval` node):** Pauses before any external Adzuna API call is made. The user can `approve`, `edit` (which validates the edited `SearchPlan` via Pydantic, increments `search_plan_version`, and re-pauses for confirmation), or `cancel` (terminating cleanly at `END`).

---

## 3. Failure Modes (Honest Assessment)

- **Location spelling mismatches:** Adzuna India returns `"Bangalore, Karnataka"` when queried for `"Bengaluru, India"`. Without alias normalization (`bengaluru` ↔ `bangalore`), strict token filtering initially dropped all 20 retrieved postings (`postings_relevant = 0`). We added `LOCATION_TOKEN_ALIASES` in `data_cleaning.py`, though unlisted city aliases could still under-match.
- **Limited skill recall:** `analyze_skills()` matches against a static `SKILL_ALIASES` dictionary (`sql`, `python`, `postgresql`, `power bi`, etc.). While 100% deterministic and immune to hallucination, it will miss emerging or domain-specific skills not in the dictionary.
- **Synchronous request latency:** Executing Gemini tool-calling + Adzuna + broadening retries inside a synchronous FastAPI route can take 20–90 seconds. Without background workers/SSE streaming, long retry chains risk HTTP client timeouts.
- **Salary sparsity:** Many Adzuna postings omit salary or mark it as predicted (`salary_is_predicted=True`), which our pipeline excludes to preserve accuracy—often resulting in `Unavailable` compensation sections on smaller samples.

---

## 4. What's Next

1. **Background execution + SSE streaming:** Move graph execution to an async worker queue and stream `research_events` over SSE so the UI shows live node-by-node progress without holding open long HTTP POSTs.
2. **Parallel LLM-assisted skill extraction with LangGraph `Send`:** Fan out batches of 200 postings in parallel using `Send`, extract normalized skills via structured output, and merge counts deterministically.
3. **Long-term memory (`LangGraph Store`):** Persist user preferences (default currency, preferred country, salary period) across runs.
4. **Live Postgres & deployment:** Wire Supabase `DATABASE_URL` in production and deploy the FastAPI backend alongside the Vercel Next.js frontend.
