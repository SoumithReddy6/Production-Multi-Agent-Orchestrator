from pathlib import Path

from agent_orchestrator.memory import MemoryStore
from agent_orchestrator.tools import ToolRegistry, execute_calculation


ROOT = Path(__file__).resolve().parents[1]


def test_safe_calculation_executes_arithmetic():
    result = execute_calculation("42 * 7 + 13")
    assert result["result"] == 307


def test_memory_persists_across_instances(tmp_path):
    db_path = tmp_path / "memory.sqlite"
    first = MemoryStore(db_path)
    first.save("u1", "Preferred deploy target is Railway")
    second = MemoryStore(db_path)
    memories = second.fetch("u1", "deploy")
    assert memories[0] == "Preferred deploy target is Railway"


def test_document_query_returns_relevant_docs(tmp_path):
    memory = MemoryStore(tmp_path / "memory.sqlite")
    registry = ToolRegistry(memory=memory, document_dir=ROOT / "data/documents")
    result = registry.query_documents("guardian safety policy", top_k=2)
    assert result["results"]
    assert any("Safety" in item["title"] for item in result["results"])
