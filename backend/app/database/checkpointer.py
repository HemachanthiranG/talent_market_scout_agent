"""Official LangGraph Postgres checkpointer lifecycle helpers."""

from __future__ import annotations

from contextlib import contextmanager
from collections.abc import Iterator
import os

from langgraph.checkpoint.postgres import PostgresSaver


@contextmanager
def postgres_checkpointer(database_url: str) -> Iterator[PostgresSaver]:
    """Open the official saver and run its own table setup/migrations once safely."""

    os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")
    with PostgresSaver.from_conn_string(database_url) as saver:
        saver.setup()
        yield saver
