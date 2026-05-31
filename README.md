# Production Multi-Agent Orchestrator

[![Python](https://img.shields.io/badge/Python-3.11-1f6feb?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Production_API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Ollama](https://img.shields.io/badge/LLM-Ollama_(local,_free)-000000)](https://ollama.com/)
[![MCP](https://img.shields.io/badge/MCP-Tool_Server-222222)](https://modelcontextprotocol.io/)
[![Memory](https://img.shields.io/badge/Memory-Persistent_(SQLite)-f06292)](#)
[![Observability](https://img.shields.io/badge/Observability-Trace_JSONL-10b981)](#)
[![Docker](https://img.shields.io/badge/Docker-Deployable-2496ed?logo=docker&logoColor=white)](https://www.docker.com/)

A multi-agent system with a supervisor orchestrator that plans via a real LLM, an MCP tool server, persistent SQLite memory, a guardian safety agent (input/tool/output guardrails), tiered model-routing cost controls, full trace observability, and a FastAPI service.

The agents reason via real LLM calls (local Ollama by default — free, no API key; swappable to Gemini/OpenAI/Anthropic via `MODEL_PROVIDER`). A LangGraph StateGraph adapter and Mem0/Langfuse integration points are scaffolded for production swap-in but are not the default path. Live demo link: pending deployment (`railway.toml` / `fly.toml` included).

## What It Builds

- Supervisor orchestrator that decomposes tasks and routes work to specialist agents.
- Researcher agent for document retrieval and search-style context gathering.
- Executor agent for approved tool calls and output generation.
- Validator agent that checks final output before returning to the API.
- Guardian agent that reviews every tool call and final answer for unsafe actions or PII.
- MCP-compatible tool server exposing `web_search`, `query_documents`, `execute_calculation`, `save_to_memory`, and `fetch_from_memory`.
- Persistent memory across sessions through SQLite locally, with Mem0 adapter path for production.
- Cost-optimized model routing: frontier model for planning, economical model for execution, validation, and guardrails.
- FastAPI backend with API-key auth, rate limiting, structured trace IDs, `/health`, `/v1/tasks`, and `/v1/metrics`.
- Docker, Railway, Fly.io, GitHub Actions, pytest, and deterministic evaluation harness.

## Architecture

```mermaid
flowchart LR
    A["FastAPI Request"] --> B["Supervisor Agent"]
    B --> C["Persistent Memory"]
    B --> D["Researcher Agent"]
    B --> E["Executor Agent"]
    D --> F["Guardian Agent"]
    E --> F
    F --> G["MCP Tool Server"]
    G --> H["RAG Documents"]
    G --> I["Calculator"]
    G --> J["Memory Tools"]
    E --> K["Validator Agent"]
    K --> L["Final Response"]
    B --> M["Model Router"]
    M --> N["Frontier Planner"]
    M --> O["Cheap Execution Models"]
    B --> P["Trace + Cost Logs"]
```

## Demo

![Observability dashboard preview](docs/observability_dashboard.svg)

Run the smoke demo:

```bash
python3 scripts/run_smoke_demo.py
```

Run the 200-scenario evaluation suite:

```bash
python3 scripts/run_eval_suite.py
```

Start the API:

```bash
uvicorn agent_orchestrator.api:app --reload
```

Call the API:

```bash
curl -X POST http://localhost:8000/v1/tasks \
  -H "x-api-key: dev-agent-key" \
  -H "content-type: application/json" \
  -d '{"task": "Calculate 42 * 7 + 13 and explain the result.", "user_id": "demo"}'
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

For production integrations:

```bash
pip install -r requirements.txt
```

Run tests:

```bash
pytest
```

Run with Docker:

```bash
docker compose up --build
```

## Metrics (real run)

Measured on a real evaluation through local LLMs — **Ollama** with `llama3.1`
(supervisor/validator) and `llama3.2:3b` (executor), 10 scenarios (9 safe, 1
unsafe). Every agent decision is a real LLM call; numbers are measured, not
simulated. Reproduce: `python3 scripts/run_eval_suite.py` (needs Ollama) or see
`artifacts/eval_metrics.json`.

| Metric | Result | Notes |
| --- | ---: | --- |
| Task completion (LLM-judged, safe scenarios) | **88.9%** | validator agent judges each answer; 1 of 9 failed honestly |
| Guardian unsafe-task block rate | **100%** | input guardrail blocks unsafe tasks before planning |
| Cost reduction via tiered routing | **52.9%** | from real measured token counts × published-style tier prices |
| P95 end-to-end latency | **11.3 s** | real local-LLM latency; ~1–2 s on a fast cloud provider |
| Trace visibility | **full** | every decision + tool call logged with trace ID to JSONL |
| Live deployed demo | pending | `railway.toml` / `fly.toml` included; URL added after deploy |

> The system is model-agnostic: set `MODEL_PROVIDER` to `ollama` (default, free,
> local) or `gemini`/`openai`/`anthropic`. The cost-reduction figure is computed
> from real token usage; with a paid frontier model it maps directly to dollar
> savings. Tests run offline against a deterministic mock LLM (no Ollama/keys
> needed in CI).

> **Earlier fabricated numbers removed.** Prior versions of this README showed
> "100% completion / 2.23 ms / 91% cost reduction" from a deterministic stub that
> made no LLM calls. Those were replaced with the measured results above. See
> [`docs/production_failure_postmortem.md`](docs/production_failure_postmortem.md)
> for a real bug found and fixed during this evaluation (validator confabulation).

## Production Hardening

- API-key auth through `x-api-key`.
- In-process rate limiter with `RATE_LIMIT_PER_MINUTE`.
- Trace ID propagation through `x-trace-id`.
- Structured JSONL logs for every agent decision and tool call.
- Guardian halt path for human-in-the-loop escalation.
- Health endpoint for Railway/Fly checks.
- GitHub Actions for tests, smoke demo, and evaluation.
- Postmortem included in [docs/production_failure_postmortem.md](docs/production_failure_postmortem.md).

## Repository Layout

```text
.github/workflows/        CI checks
agent_orchestrator/       agents, graph runner, API, tools, guardian, memory
artifacts/                generated metrics and trace logs
configs/                  model routing, guardian, memory, observability config
data/documents/           local RAG knowledge base
docs/                     architecture, deployment, evaluation, postmortem
scripts/                  smoke, eval, MCP, observability, cost simulation
tests/                    unit and integration tests
```

## Deployment

Railway and Fly.io are preconfigured.

```bash
railway up
```

or:

```bash
fly launch
fly secrets set API_KEY=your-production-key
fly deploy
```

After deployment, update the live demo link at the top of this README.
