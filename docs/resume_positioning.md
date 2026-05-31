# Resume Positioning

Suggested resume bullet:

Built a production-style multi-agent orchestrator with supervisor routing, specialist agents, MCP-compatible tools, persistent memory, guardian governance, model-routing cost controls, FastAPI deployment, structured trace logging, API-key auth, rate limiting, Docker, CI, and a 200-scenario evaluation suite.

Interview talk track:

- "I used a supervisor pattern instead of one mega-agent because it makes state, validation, and safety boundaries easier to reason about."
- "Every tool call is checked by a guardian before execution, and unsafe actions halt the workflow."
- "The memory layer persists user context across sessions; the local implementation uses SQLite and the production adapter is Mem0-ready."
- "The project has an operations story: trace IDs, rate limiting, auth, deployment config, and a postmortem from a real hardening issue."
