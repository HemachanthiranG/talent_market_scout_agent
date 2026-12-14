from langgraph.checkpoint.memory import MemorySaver

import pytest

from app.clarification_graph import build_clarification_graph
from app.database.repositories import InMemoryRunRepository, RunAuthorizationError
from app.schemas import HiringRequest, RunStatus
from app.services.research_runs import ResearchRunService


def test_pause_then_resume_with_a_separately_compiled_graph_and_same_thread() -> None:
    repository = InMemoryRunRepository()
    durable_test_checkpointer = MemorySaver()
    service = ResearchRunService(graph=build_clarification_graph(durable_test_checkpointer), repository=repository)
    paused = service.start(user_id="user-1", request=HiringRequest(role="Engineer", location="Bengaluru"))
    assert paused.status is RunStatus.CLARIFYING
    assert paused.pending_interaction["kind"] == "clarification"

    restarted_service = ResearchRunService(graph=build_clarification_graph(durable_test_checkpointer), repository=repository)
    completed = restarted_service.resume_clarification(user_id="user-1", run_id=paused.run_id, answers={"role_specialization": "Software Engineer"})
    assert completed.status is RunStatus.PLANNING
    assert completed.pending_interaction is None
    assert len(repository.interactions) == 2
    assert repository.runs[paused.run_id].thread_id == paused.thread_id


def test_run_owner_is_required_to_resume() -> None:
    repository = InMemoryRunRepository()
    service = ResearchRunService(graph=build_clarification_graph(MemorySaver()), repository=repository)
    run = service.start(user_id="owner", request=HiringRequest(role="Engineer", location="Bengaluru"))
    with pytest.raises(RunAuthorizationError):
        service.resume_clarification(user_id="other-user", run_id=run.run_id, answers={"role_specialization": "Software Engineer"})
