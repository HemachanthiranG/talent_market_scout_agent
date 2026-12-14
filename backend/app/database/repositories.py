"""Application record persistence; all SQL uses parameters."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row

from app.schemas import RunStatus


class RunNotFoundError(LookupError):
    pass


class RunAuthorizationError(PermissionError):
    pass


@dataclass(frozen=True)
class ResearchRun:
    run_id: str
    user_id: str | None
    thread_id: str
    status: RunStatus
    original_request: dict[str, Any]
    pending_interaction: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class RunRepository(Protocol):
    def create_run(self, *, user_id: str | None, original_request: dict[str, Any]) -> ResearchRun: ...
    def list_runs(self, *, user_id: str | None, limit: int = 20) -> list[ResearchRun]: ...
    def get_owned_run(self, *, run_id: str, user_id: str | None) -> ResearchRun: ...
    def update_execution(self, *, run_id: str, status: RunStatus, pending_interaction: dict[str, Any] | None) -> ResearchRun: ...
    def record_interaction(self, *, run_id: str, interaction_type: str, payload: dict[str, Any], submitted: bool) -> None: ...
    def record_event(self, *, run_id: str, event_type: str, payload: dict[str, Any]) -> None: ...
    def save_report(self, *, run_id: str, report: dict[str, Any], report_markdown: str) -> None: ...
    def get_report(self, *, run_id: str) -> tuple[dict[str, Any], str] | None: ...
    def list_events(self, *, run_id: str) -> list[dict[str, Any]]: ...


def _thread_id(*, user_id: str | None, run_id: str) -> str:
    namespace = user_id or "anonymous"
    return f"research:{namespace}:{run_id}"


@dataclass
class InMemoryRunRepository:
    """Test double; production must use PostgresRunRepository."""

    runs: dict[str, ResearchRun] = field(default_factory=dict)
    interactions: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    reports: dict[str, tuple[dict[str, Any], str]] = field(default_factory=dict)

    def create_run(self, *, user_id: str | None, original_request: dict[str, Any]) -> ResearchRun:
        run_id = str(uuid4())
        now = datetime.now(UTC)
        run = ResearchRun(run_id, user_id, _thread_id(user_id=user_id, run_id=run_id), RunStatus.DRAFT, original_request, None, now, now)
        self.runs[run_id] = run
        return run

    def list_runs(self, *, user_id: str | None, limit: int = 20) -> list[ResearchRun]:
        owned = [run for run in self.runs.values() if run.user_id == user_id]
        owned.sort(key=lambda r: r.updated_at, reverse=True)
        return owned[:limit]

    def get_owned_run(self, *, run_id: str, user_id: str | None) -> ResearchRun:
        run = self.runs.get(run_id)
        if not run:
            raise RunNotFoundError(run_id)
        if run.user_id != user_id:
            raise RunAuthorizationError(run_id)
        return run

    def update_execution(self, *, run_id: str, status: RunStatus, pending_interaction: dict[str, Any] | None) -> ResearchRun:
        run = self.runs[run_id]
        updated = ResearchRun(run.run_id, run.user_id, run.thread_id, status, run.original_request, pending_interaction, run.created_at, datetime.now(UTC))
        self.runs[run_id] = updated
        return updated

    def record_interaction(self, *, run_id: str, interaction_type: str, payload: dict[str, Any], submitted: bool) -> None:
        self.interactions.append({"run_id": run_id, "type": interaction_type, "payload": payload, "submitted": submitted})

    def record_event(self, *, run_id: str, event_type: str, payload: dict[str, Any]) -> None:
        self.events.append({"run_id": run_id, "event_type": event_type, "payload": payload, "created_at": datetime.now(UTC).isoformat()})

    def save_report(self, *, run_id: str, report: dict[str, Any], report_markdown: str) -> None:
        self.reports[run_id] = (report, report_markdown)

    def get_report(self, *, run_id: str) -> tuple[dict[str, Any], str] | None:
        return self.reports.get(run_id)

    def list_events(self, *, run_id: str) -> list[dict[str, Any]]:
        return [event for event in self.events if event["run_id"] == run_id]


class PostgresRunRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url

    def setup(self) -> None:
        schema = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
        with psycopg.connect(self.database_url, autocommit=True, row_factory=dict_row) as connection:
            connection.execute(schema)

    def create_run(self, *, user_id: str | None, original_request: dict[str, Any]) -> ResearchRun:
        run_id = str(uuid4())
        thread_id = _thread_id(user_id=user_id, run_id=run_id)
        with self._connection() as connection:
            row = connection.execute(
                """INSERT INTO research_runs (run_id, user_id, thread_id, status, original_request)
                   VALUES (%s, %s, %s, %s, %s) RETURNING *""",
                (run_id, user_id, thread_id, RunStatus.DRAFT.value, json.dumps(original_request)),
            ).fetchone()
        return self._row_to_run(row)

    def list_runs(self, *, user_id: str | None, limit: int = 20) -> list[ResearchRun]:
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT * FROM research_runs
                   WHERE user_id IS NOT DISTINCT FROM %s
                   ORDER BY updated_at DESC
                   LIMIT %s""",
                (user_id, limit),
            ).fetchall()
        return [self._row_to_run(row) for row in rows]

    def get_owned_run(self, *, run_id: str, user_id: str | None) -> ResearchRun:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM research_runs WHERE run_id = %s", (run_id,)).fetchone()
        if not row:
            raise RunNotFoundError(run_id)
        run = self._row_to_run(row)
        if run.user_id != user_id:
            raise RunAuthorizationError(run_id)
        return run

    def update_execution(self, *, run_id: str, status: RunStatus, pending_interaction: dict[str, Any] | None) -> ResearchRun:
        with self._connection() as connection:
            row = connection.execute(
                """UPDATE research_runs SET status = %s, pending_interaction = %s, updated_at = NOW()
                   WHERE run_id = %s RETURNING *""",
                (status.value, json.dumps(pending_interaction) if pending_interaction else None, run_id),
            ).fetchone()
        if not row:
            raise RunNotFoundError(run_id)
        return self._row_to_run(row)

    def list_runs(self, *, user_id: str | None, limit: int = 20) -> list[ResearchRun]:
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT * FROM research_runs
                   WHERE user_id IS NOT DISTINCT FROM %s
                   ORDER BY updated_at DESC
                   LIMIT %s""",
                (user_id, limit),
            ).fetchall()
        return [self._row_to_run(row) for row in rows]

    def record_interaction(self, *, run_id: str, interaction_type: str, payload: dict[str, Any], submitted: bool) -> None:
        with self._connection() as connection:
            connection.execute(
                """INSERT INTO human_interactions (interaction_id, run_id, interaction_type, payload, submitted_at)
                   VALUES (%s, %s, %s, %s, CASE WHEN %s THEN NOW() ELSE NULL END)""",
                (str(uuid4()), run_id, interaction_type, json.dumps(payload), submitted),
            )

    def record_event(self, *, run_id: str, event_type: str, payload: dict[str, Any]) -> None:
        with self._connection() as connection:
            connection.execute("INSERT INTO research_events (event_id, run_id, event_type, payload) VALUES (%s, %s, %s, %s)", (str(uuid4()), run_id, event_type, json.dumps(payload)))

    def save_report(self, *, run_id: str, report: dict[str, Any], report_markdown: str) -> None:
        with self._connection() as connection:
            connection.execute(
                """INSERT INTO market_reports (run_id, report, report_markdown)
                   VALUES (%s, %s, %s)
                   ON CONFLICT (run_id) DO UPDATE SET report = EXCLUDED.report, report_markdown = EXCLUDED.report_markdown""",
                (run_id, json.dumps(report), report_markdown),
            )

    def get_report(self, *, run_id: str) -> tuple[dict[str, Any], str] | None:
        with self._connection() as connection:
            row = connection.execute("SELECT report, report_markdown FROM market_reports WHERE run_id = %s", (run_id,)).fetchone()
        if not row:
            return None
        return row["report"], row["report_markdown"]

    def list_events(self, *, run_id: str) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT event_id, run_id, event_type, payload, created_at FROM research_events WHERE run_id = %s ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()
        return [
            {
                "event_id": str(row["event_id"]),
                "run_id": str(row["run_id"]),
                "event_type": row["event_type"],
                "payload": row["payload"],
                "created_at": row["created_at"].isoformat(),
            }
            for row in rows
        ]

    def _connection(self):
        return psycopg.connect(self.database_url, autocommit=True, row_factory=dict_row)

    @staticmethod
    def _row_to_run(row: dict[str, Any]) -> ResearchRun:
        return ResearchRun(str(row["run_id"]), row["user_id"], row["thread_id"], RunStatus(row["status"]), row["original_request"], row["pending_interaction"], row["created_at"], row["updated_at"])
