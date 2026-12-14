from langgraph.types import Command

from app.clarification_graph import build_clarification_graph
from app.schemas import HiringRequest, RunStatus


def test_clear_request_skips_clarification_interrupt() -> None:
    graph = build_clarification_graph()
    result = graph.invoke(
        {"original_request": HiringRequest(role="Data Analyst", location="Bengaluru, India")},
        {"configurable": {"thread_id": "clear-request"}},
    )

    assert "__interrupt__" not in result
    assert result["status"] == RunStatus.PLANNING
    assert result["normalized_request"].target_postings == 100


def test_ambiguous_request_interrupts_and_resumes_on_same_thread() -> None:
    graph = build_clarification_graph()
    config = {"configurable": {"thread_id": "ambiguous-request"}}
    paused = graph.invoke({"original_request": HiringRequest(role="Engineer", location="Bengaluru, India")}, config)

    pending = paused["__interrupt__"][0].value
    assert pending["kind"] == "clarification"
    assert pending["questions"][0]["id"] == "role_specialization"

    resumed = graph.invoke(Command(resume={"answers": {"role_specialization": "Software Engineer"}}), config)
    assert "__interrupt__" not in resumed
    assert resumed["status"] == RunStatus.PLANNING
    assert resumed["normalized_request"].role == "Software Engineer"
    assert len(resumed["clarification_history"]) == 1


def test_vague_answers_are_bounded_at_two_rounds() -> None:
    graph = build_clarification_graph()
    config = {"configurable": {"thread_id": "vague-answer"}}
    graph.invoke({"original_request": HiringRequest(role="Engineer", location="Bengaluru, India")}, config)

    follow_up = graph.invoke(Command(resume={"answers": {"role_specialization": "Engineering"}}), config)
    assert follow_up["__interrupt__"][0].value["round"] == 2

    failed = graph.invoke(Command(resume={"answers": {"role_specialization": "Engineer"}}), config)
    assert failed["status"] == RunStatus.FAILED
    assert failed["errors"][0]["code"] == "CLARIFICATION_UNRESOLVED"
