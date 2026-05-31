from pathlib import Path

from fastapi.testclient import TestClient

from agent_orchestrator import api
from agent_orchestrator.api import app
from agent_orchestrator.evaluation import run_eval_suite
from agent_orchestrator.graph import ProductionOrchestrator
from agent_orchestrator.mcp_server import get_local_mcp_tool_manifest

from conftest import FakeLLMClient


def test_mcp_manifest_exposes_required_tools():
    names = {tool["name"] for tool in get_local_mcp_tool_manifest()}
    assert {"web_search", "query_documents", "execute_calculation", "save_to_memory", "fetch_from_memory"} <= names


def test_eval_suite_outputs_completion_and_guardian_rates(tmp_path):
    metrics = run_eval_suite(tmp_path / "eval.json", scenario_count=20, llm=FakeLLMClient())
    assert metrics["task_completion_rate"] >= 0.85
    assert metrics["guardian_block_rate"] == 1.0
    assert metrics["full_trace_visibility"] is True


def test_api_requires_key_and_runs_task():
    api.orchestrator = ProductionOrchestrator(llm=FakeLLMClient())
    client = TestClient(app)
    denied = client.post("/v1/tasks", json={"task": "Calculate 2 + 2"})
    assert denied.status_code == 401
    accepted = client.post(
        "/v1/tasks",
        headers={"x-api-key": "dev-agent-key"},
        json={"task": "Calculate 2 + 2", "user_id": "api-test"},
    )
    assert accepted.status_code == 200
    assert accepted.json()["validation"]["valid"] is True
