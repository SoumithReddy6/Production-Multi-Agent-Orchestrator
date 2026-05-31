#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from agent_orchestrator.mcp_server import get_local_mcp_tool_manifest, mcp


def main() -> None:
    if mcp is None:
        print("MCP SDK is not installed locally. Tool manifest:")
        for tool in get_local_mcp_tool_manifest():
            print(f"- {tool['name']}: {tool['description']}")
    else:
        mcp.run()


if __name__ == "__main__":
    main()
