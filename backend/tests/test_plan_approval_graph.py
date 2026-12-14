from langgraph.types import Command

from app.agents.plan_approval_graph import build_plan_approval_graph
from app.schemas import RunStatus, SearchPlan


def _plan() -> SearchPlan:
    return SearchPlan(title_variants=("Data Analyst",), country="in", location_scope="Bengaluru", date_range_days=90, target_postings=100)


def test_approve_proceeds_after_distinct_plan_interrupt() -> None:
    graph = build_plan_approval_graph()
    config = {"configurable": {"thread_id": "plan-approve"}}
    paused = graph.invoke({"search_plan": _plan()}, config)
    assert paused["__interrupt__"][0].value["kind"] == "search_plan_approval"
    completed = graph.invoke(Command(resume={"decision": "approve", "edits": None}), config)
    assert completed["status"] is RunStatus.FETCHING
    assert completed["search_plan_approved"] is True


def test_edit_re_presents_validated_new_plan_version() -> None:
    graph = build_plan_approval_graph()
    config = {"configurable": {"thread_id": "plan-edit"}}
    graph.invoke({"search_plan": _plan()}, config)
    paused_again = graph.invoke(Command(resume={"decision": "edit", "edits": {"title_variants": ["Data Analyst", "Business Analyst"], "country": "in", "location_scope": "Bengaluru", "date_range_days": 60, "target_postings": 80, "filters": {}}}), config)
    assert paused_again["__interrupt__"][0].value["version"] == 2
    assert paused_again["__interrupt__"][0].value["plan"]["date_range_days"] == 60


def test_cancel_is_terminal_and_keeps_audit_history() -> None:
    graph = build_plan_approval_graph()
    config = {"configurable": {"thread_id": "plan-cancel"}}
    graph.invoke({"search_plan": _plan()}, config)
    cancelled = graph.invoke(Command(resume={"decision": "cancel", "edits": None}), config)
    assert cancelled["status"] is RunStatus.CANCELLED
    assert cancelled["search_plan_approved"] is False
    assert cancelled["plan_approval_history"][0]["decision"] == "cancel"


def test_invalid_edit_is_represented_without_fetching() -> None:
    graph = build_plan_approval_graph()
    config = {"configurable": {"thread_id": "plan-invalid-edit"}}
    graph.invoke({"search_plan": _plan()}, config)
    paused_again = graph.invoke(Command(resume={"decision": "edit", "edits": None}), config)
    assert paused_again["__interrupt__"][0].value["kind"] == "search_plan_approval"
    assert paused_again["plan_approval_history"][0]["decision"] == "invalid"
