-- Application-owned records. LangGraph checkpoint tables are created only by
-- PostgresSaver.setup(), never by this migration.
CREATE TABLE IF NOT EXISTS research_runs (
    run_id UUID PRIMARY KEY,
    user_id TEXT NULL,
    thread_id TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    original_request JSONB NOT NULL,
    pending_interaction JSONB NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS human_interactions (
    interaction_id UUID PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES research_runs(run_id) ON DELETE RESTRICT,
    interaction_type TEXT NOT NULL,
    payload JSONB NOT NULL,
    submitted_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS search_plans (
    plan_id UUID PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES research_runs(run_id) ON DELETE RESTRICT,
    version INTEGER NOT NULL,
    plan JSONB NOT NULL,
    decision TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (run_id, version)
);

CREATE TABLE IF NOT EXISTS market_reports (
    run_id UUID PRIMARY KEY REFERENCES research_runs(run_id) ON DELETE RESTRICT,
    report JSONB NOT NULL,
    report_markdown TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS research_events (
    event_id UUID PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES research_runs(run_id) ON DELETE RESTRICT,
    event_type TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS research_runs_user_id_idx ON research_runs (user_id);
CREATE INDEX IF NOT EXISTS human_interactions_run_id_idx ON human_interactions (run_id);
CREATE INDEX IF NOT EXISTS research_events_run_id_created_at_idx ON research_events (run_id, created_at);
