from datetime import UTC, datetime
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver

from app.agents.research_graph import build_research_graph
from app.database.repositories import InMemoryRunRepository
from app.main import create_app
from app.schemas import JobPostingNormalized, NormalizedHiringRequest, SalaryPeriod, SearchPlan
from app.services.research_runs import ResearchRunService


def _sample_posting(idx: int, *, title: str, location: str, salary: float = 120000.0) -> JobPostingNormalized:
    return JobPostingNormalized(
        source="adzuna",
        source_job_id=f"job-{idx}",
        title=title,
        employer=f"Employer {idx % 3}",
        location_text=location,
        description_text="Requires Python, SQL, and PostgreSQL experience.",
        canonical_url=f"https://example.com/jobs/{idx}",
        posted_at=datetime.now(UTC),
        salary_min=salary,
        salary_max=salary + 20000,
        salary_currency="USD",
        salary_period=SalaryPeriod.ANNUAL,
        salary_is_predicted=False,
        retrieved_at=datetime.now(UTC),
    )


def _make_client(fetcher) -> TestClient:
    graph = build_research_graph(fetcher=fetcher, checkpointer=MemorySaver(), default_country="us")
    service = ResearchRunService(graph=graph, repository=InMemoryRunRepository())
    return TestClient(create_app(service=service))


def test_clear_request_end_to_end_via_api() -> None:
    def fake_fetcher(plan: SearchPlan, request: NormalizedHiringRequest) -> list[JobPostingNormalized]:
        return [_sample_posting(i, title="Data Analyst", location="Bengaluru, India") for i in range(1, 4)]

    client = _make_client(fake_fetcher)
    created = client.post(
        "/api/research",
        json={"role": "Data Analyst", "location": "Bengaluru, India", "target_postings": 3},
        headers={"x-user-id": "user-a"},
    )
    assert created.status_code == 201
    run = created.json()
    assert run["status"] == "awaiting_approval"
    assert run["pending_interaction"]["kind"] == "search_plan_approval"
    assert run["pending_interaction"]["plan"]["country"] == "in"

    run_id = run["run_id"]
    not_ready = client.get(f"/api/research/{run_id}/report", headers={"x-user-id": "user-a"})
    assert not_ready.status_code == 409

    approved = client.post(
        f"/api/research/{run_id}/approve-plan",
        json={"decision": "approve", "edits": None},
        headers={"x-user-id": "user-a"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"

    report = client.get(f"/api/research/{run_id}/report", headers={"x-user-id": "user-a"})
    assert report.status_code == 200
    brief = report.json()
    assert brief["role"] == "Data Analyst"
    assert brief["demand"]["total_relevant_postings"] == 3
    assert any(skill["name"] == "postgresql" for skill in brief["skills"])

    events = client.get(f"/api/research/{run_id}/events", headers={"x-user-id": "user-a"})
    assert events.status_code == 200
    assert len(events.json()["events"]) >= 2

    listed = client.get("/api/research", headers={"x-user-id": "user-a"})
    assert listed.status_code == 200
    assert len(listed.json()["runs"]) == 1
    assert listed.json()["runs"][0]["run_id"] == run_id
    assert listed.json()["runs"][0]["original_request"]["role"] == "Data Analyst"


def test_ambiguous_request_clarifies_edits_and_completes() -> None:
    calls = 0

    def fake_fetcher(plan: SearchPlan, request: NormalizedHiringRequest) -> list[JobPostingNormalized]:
        nonlocal calls
        calls += 1
        if calls == 1:
            return [_sample_posting(1, title="Software Engineer", location="Austin, Texas")]
        return [_sample_posting(2, title="Software Engineer", location="Austin, Texas")]

    client = _make_client(fake_fetcher)
    created = client.post(
        "/api/research",
        json={"role": "Engineer", "location": "Texas", "target_postings": 2},
    )
    assert created.status_code == 201
    run = created.json()
    assert run["status"] == "clarifying"
    assert len(run["pending_interaction"]["questions"]) == 2

    run_id = run["run_id"]
    clarified = client.post(
        f"/api/research/{run_id}/clarify",
        json={"answers": {"role_specialization": "Software Engineer", "location_scope": "Austin, Texas"}},
    )
    assert clarified.status_code == 200
    assert clarified.json()["status"] == "awaiting_approval"
    plan = clarified.json()["pending_interaction"]["plan"]

    edited_plan = {**plan, "target_postings": 2, "title_variants": ["Software Engineer", "Backend Engineer"]}
    edited = client.post(
        f"/api/research/{run_id}/approve-plan",
        json={"decision": "edit", "edits": edited_plan},
    )
    assert edited.status_code == 200
    assert edited.json()["status"] == "awaiting_approval"
    assert edited.json()["pending_interaction"]["version"] == 2

    approved = client.post(
        f"/api/research/{run_id}/approve-plan",
        json={"decision": "approve", "edits": None},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"
    assert calls == 2

    report = client.get(f"/api/research/{run_id}/report")
    assert report.status_code == 200
    assert report.json()["demand"]["total_relevant_postings"] == 2


def test_fetcher_error_and_authorization_handled_gracefully() -> None:
    def failing_fetcher(plan: SearchPlan, request: NormalizedHiringRequest) -> list[JobPostingNormalized]:
        raise RuntimeError("Adzuna rate limit exceeded")

    client = _make_client(failing_fetcher)
    created = client.post(
        "/api/research",
        json={"role": "Data Analyst", "location": "Austin, Texas", "target_postings": 5},
        headers={"x-user-id": "owner"},
    )
    run_id = created.json()["run_id"]

    forbidden = client.get(f"/api/research/{run_id}", headers={"x-user-id": "intruder"})
    assert forbidden.status_code == 403

    missing = client.get("/api/research/non-existent-id", headers={"x-user-id": "owner"})
    assert missing.status_code == 404

    approved = client.post(
        f"/api/research/{run_id}/approve-plan",
        json={"decision": "approve", "edits": None},
        headers={"x-user-id": "owner"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"

    report = client.get(f"/api/research/{run_id}/report", headers={"x-user-id": "owner"})
    assert report.status_code == 200
    assert report.json()["demand"]["total_relevant_postings"] == 0
    assert any("Adzuna rate limit exceeded" in err for err in report.json()["run_notes"]["errors"])
