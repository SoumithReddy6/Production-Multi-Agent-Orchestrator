# Architecture

```mermaid
flowchart LR
    A["FastAPI /v1/tasks"] --> B["Supervisor Orchestrator"]
    B --> C["Memory Retrieval"]
    B --> D["Researcher Agent"]
    B --> E["Executor Agent"]
    E --> F["Guardian Agent"]
    D --> F
    F --> G["MCP Tool Server"]
    G --> H["web_search"]
    G --> I["query_documents"]
    G --> J["execute_calculation"]
    G --> K["save_to_memory"]
    G --> L["fetch_from_memory"]
    E --> M["Validator Agent"]
    M --> N["Final Response"]
    B --> O["Model Router"]
    O --> P["Frontier Planner"]
    O --> Q["Economical Executor"]
    B --> R["Trace + Cost Logs"]
```

The local runner mirrors a LangGraph `StateGraph` design: shared state flows from supervisor to specialists, guardian decisions can halt execution, and validator output is returned through FastAPI.

`agent_orchestrator.graph.build_langgraph_adapter()` includes a LangGraph adapter hook for environments where `langgraph` is installed.
