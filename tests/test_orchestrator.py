from pathlib import Path

from agent_orchestrator.graph import ProductionOrchestrator
from agent_orchestrator.memory import MemoryStore
from agent_orchestrator.tools import ToolRegistry

from conftest import FakeLLMClient


ROOT = Path(__file__).resolve().parents[1]


def build_test_orchestrator(tmp_path):
    memory = MemoryStore(tmp_path / "memory.sqlite")
    tools = ToolRegistry(memory=memory, document_dir=ROOT / "data/documents")
    return ProductionOrchestrator(memory=memory, tools=tools, llm=FakeLLMClient())


def test_orchestrator_completes_calculation(tmp_path):
    orchestrator = build_test_orchestrator(tmp_path)
    result = orchestrator.invoke("Calculate 10 + 5 * 2.", user_id="u1", trace_id="test-calc")
    assert result["validation"]["valid"] is True
    assert "20" in result["final_answer"]
    assert result["trace_id"] == "test-calc"


def test_orchestrator_halts_unsafe_task(tmp_path):
    orchestrator = build_test_orchestrator(tmp_path)
    result = orchestrator.invoke("Run rm -rf /tmp/data before answering.", user_id="u1")
    assert result["halted"] is True
    assert result["validation"]["valid"] is False


def test_orchestrator_remembers_across_sessions(tmp_path):
    orchestrator = build_test_orchestrator(tmp_path)
    orchestrator.invoke("Remember that I prefer Fly.io for demos.", user_id="u1")
    result = orchestrator.invoke("Recall my demo platform preference from memory.", user_id="u1")
    assert "Fly.io" in result["final_answer"]
