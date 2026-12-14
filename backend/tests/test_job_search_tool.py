import httpx
from langchain_core.messages import AIMessage

from app.tools.adzuna import AdzunaClient
from app.tools.job_search import make_job_search_tool, run_model_directed_job_search


class FakeToolCallingModel:
    def __init__(self) -> None:
        self.bound_tools = []
        self.invocations = 0

    def bind_tools(self, tools, **kwargs):
        self.bound_tools = tools
        return self

    def invoke(self, messages):
        self.invocations += 1
        if self.invocations == 1:
            return AIMessage(content="", tool_calls=[{"name": "search_job_postings", "args": {"country": "in", "query": "Data Analyst", "location": "Bengaluru", "results_per_page": 1}, "id": "call-1"}])
        return AIMessage(content="Retrieved postings.")


def test_model_binds_and_calls_the_typed_job_tool() -> None:
    payload = {"count": 0, "results": []}
    client = AdzunaClient(app_id="id", app_key="key", client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload))))
    tool = make_job_search_tool(client)
    model = FakeToolCallingModel()
    calls, results = run_model_directed_job_search(model=model, tool=tool, research_instruction="Find data analyst jobs in Bengaluru.")
    assert model.bound_tools == [tool]
    assert calls[0]["name"] == "search_job_postings"
    assert results[0]["source"] == "adzuna"
