# Talent Market Scout Agent

A human-in-the-loop (HITL) AI agent built with **LangGraph**, **LangChain**, **FastAPI**, and **Next.js** that turns a hiring request into an evidence-backed talent market brief (JSON & Markdown) using live **Adzuna** job postings and **Gemini**.

---

## What It Does

1. **Intake & Normalize:** Accepts a hiring request (`role`, `location`, and optional `seniority`, `work_mode`, `employment_type`, `currency`, `target_postings`, `date_range_days`) into a typed `ResearchGraphState`.
2. **Clarify (HITL Pause 1):** Detects ambiguous roles (e.g., `"Engineer"`) or overly broad locations (e.g., `"Texas"`), pauses via LangGraph `interrupt()`, asks 1–3 targeted questions, and resumes on the same thread via `Command(resume=...)`. Clear requests (e.g., `"Data Analyst, Bengaluru, India"`) skip this pause.
3. **Search Plan Approval (HITL Pause 2):** Builds a `SearchPlan` (title variants, inferred country code, location scope, date window, filters) and pauses via `interrupt()` so the user can **approve**, **edit**, or **cancel** before any external job API call occurs.
4. **Model-Directed Tool Calling & Retry Loop:** Binds the Adzuna search `@tool` (`search_job_postings`) to Gemini within a bounded call budget, deduplicates postings, filters for relevance, and broadens the search **at most twice** if relevant postings are below target.
5. **Deterministic Analysis & Brief Generation:**
   - **Demand & Volume:** Relevant posting count, recency buckets (`0–30`, `31–60`, `61–90`, `>90` days), and top hiring employers.
   - **Compensation:** Employer-disclosed salary range (min, max, P25, median, P75) and disclosure rate, grouped by currency and period (predicted salaries excluded).
   - **Skills:** Counted once per posting with alias normalization (e.g., `postgres` → `postgresql`, `gcp` → `google cloud`).
   - **Batching:** Splits `>200` postings into 200-record batches and merges results safely.
   - **Structured Output:** Produces a Pydantic `MarketBrief` exported as JSON and Markdown, with `High`/`Medium`/`Low` confidence tags, `HiringOutlook`, `RunNotes`, and traceable `source_job_id` evidence.

---

## Project Structure

```text
talent_market_scout_agent/
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   │   ├── research_graph.py       # Unified end-to-end LangGraph StateGraph
│   │   │   ├── plan_approval_graph.py  # Plan approval interrupt/resume nodes
│   │   │   └── search_quality_graph.py # Quality & broadening retry subgraph
│   │   ├── database/
│   │   │   ├── checkpointer.py         # LangGraph PostgresSaver lifecycle
│   │   │   ├── repositories.py         # InMemory & Postgres run repositories
│   │   │   └── schema.sql              # App tables (runs, interactions, reports, events)
│   │   ├── services/
│   │   │   ├── data_cleaning.py        # Deduplication, relevance & location aliases
│   │   │   ├── job_collection.py       # Sufficiency & bounded broadening policy
│   │   │   ├── llm.py                  # Gemini task model selection & telemetry
│   │   │   ├── market_analysis.py      # Deterministic metrics & 200-posting batching
│   │   │   ├── report_generator.py     # MarketBrief builder + JSON/Markdown export
│   │   │   └── research_runs.py        # Run-owned graph start/resume/cancel service
│   │   ├── tools/
│   │   │   ├── adzuna.py               # Bounded Adzuna API client
│   │   │   └── job_search.py           # @tool definition & model-directed loop
│   │   ├── clarification_graph.py      # Clarification interrupt/resume nodes
│   │   ├── config.py                   # Pydantic Settings validation
│   │   ├── main.py                     # FastAPI endpoints (/api/research...)
│   │   ├── schemas.py                  # Strict Pydantic v2 contracts
│   │   └── state.py                    # Typed ResearchGraphState
│   └── tests/                          # Unit, API, and opt-in live smoke tests
├── frontend/                           # Next.js 16 + React 19 + Tailwind + Supabase SSR
├── docs/                               # Architecture, API, HITL, and deployment specs
├── samples/                            # Sample clear & ambiguous runs (JSON + Markdown)
└── .env.example                        # Environment variable template (no secrets)
```

---

## Setup & Running Locally

### 1. Environment Variables
Copy `.env.example` to `.env` in the project root and fill in your credentials:
- `GEMINI_API_KEY` — Google Gemini API key
- `ADZUNA_APP_ID` & `ADZUNA_APP_KEY` — Adzuna Jobs API credentials
- `FRONTEND_ORIGIN` — e.g. `http://localhost:3000`
- `DATABASE_URL` — *(Optional for local dev)* PostgreSQL URI (e.g. Supabase). If left blank, the backend uses `InMemoryRunRepository` and `MemorySaver` in development.

For the frontend, configure `frontend/.env.local` with `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` (and Supabase public URL/key if using auth).

### 2. Backend (FastAPI + LangGraph)
```bash
cd backend
# Create/activate Python 3.12 venv and install dependencies (e.g. with uv)
uv sync
.venv/Scripts/python -m uvicorn app.main:app --reload --env-file ../.env --port 8000
```
Health check: `GET http://127.0.0.1:8000/api/health`

### 3. Frontend (Next.js)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

### 4. Running Tests
```bash
cd backend
.venv/Scripts/pytest.exe -q
```
Opt-in live smoke tests (require valid `.env` keys):
```bash
RUN_LIVE_ADZUNA_SMOKE=1 RUN_LIVE_PROVIDER_SMOKE=1 .venv/Scripts/pytest.exe tests/test_live_adzuna_smoke.py tests/test_live_gemini_tool_smoke.py -v
```

---

## Known Limitations

- **Adzuna API coverage & salary disclosure:** Adzuna does not cover all vacancies in a market, and many postings omit salary or provide predicted estimates (which are excluded from disclosed salary statistics).
- **Deterministic skill dictionary:** Skill extraction uses a curated alias map (`SKILL_ALIASES`) rather than open-ended LLM extraction per posting, trading recall on niche tools for 100% deterministic, reproducible counts.
- **Synchronous request execution:** `POST /api/research` and `POST /api/research/{run_id}/approve-plan` run the graph synchronously per HTTP request; live Gemini + Adzuna calls typically take 20–40 seconds (or longer if broadening retries trigger).
- **No cross-currency FX conversion:** If postings mix currencies or periods, they are reported in separate `SalaryStatistics` groups rather than converted with live FX rates.
- **No true supply-side data:** `HiringOutlook` is directional based on observed posting demand and disclosure/competition signals, not actual candidate supply counts.
