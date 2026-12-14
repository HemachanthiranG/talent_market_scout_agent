"""Opt-in checkpoint/database integration test. Requires disposable PostgreSQL."""

import os

import pytest
from langgraph.types import Command

from app.clarification_graph import build_clarification_graph
from app.database.checkpointer import postgres_checkpointer
from app.schemas import HiringRequest, RunStatus


@pytest.mark.skipif(os.getenv("RUN_LIVE_POSTGRES_TEST") != "1", reason="set RUN_LIVE_POSTGRES_TEST=1 with a disposable DATABASE_URL")
def test_postgres_checkpoint_survives_separate_graph_compilation() -> None:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is not configured")
    with postgres_checkpointer(database_url) as saver:
        config = {"configurable": {"thread_id": "milestone-6-opt-in-test"}}
        first = build_clarification_graph(saver).invoke({"original_request": HiringRequest(role="Engineer", location="Bengaluru")}, config)
        assert first["__interrupt__"]
        resumed = build_clarification_graph(saver).invoke(Command(resume={"answers": {"role_specialization": "Software Engineer"}}), config)
        assert resumed["status"] is RunStatus.PLANNING
