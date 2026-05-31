from __future__ import annotations

import os

from agent_orchestrator.memory import MemoryStore
from agent_orchestrator.tools import ToolRegistry


registry = ToolRegistry(MemoryStore(), os.getenv("DOCUMENT_DIR", "data/documents"))


def get_local_mcp_tool_manifest() -> list[dict[str, str]]:
    return registry.manifest()


try:
    from mcp.server.fastmcp import FastMCP  # type: ignore

    mcp = FastMCP("production-multi-agent-orchestrator")

    @mcp.tool()
    def web_search(query: str) -> dict:
        return registry.web_search(query)

    @mcp.tool()
    def query_documents(query: str, top_k: int = 3) -> dict:
        return registry.query_documents(query, top_k)

    @mcp.tool()
    def execute_calculation(expression: str) -> dict:
        return registry.execute_calculation(expression)

    @mcp.tool()
    def save_to_memory(user_id: str, fact: str) -> dict:
        return registry.save_to_memory(user_id, fact)

    @mcp.tool()
    def fetch_from_memory(user_id: str, query: str = "", limit: int = 5) -> dict:
        return registry.fetch_from_memory(user_id, query, limit)

except Exception:
    mcp = None


if __name__ == "__main__":
    if mcp is None:
        print("MCP SDK is not installed. Install with `pip install mcp` to run the server.")
        print(get_local_mcp_tool_manifest())
    else:
        mcp.run()
