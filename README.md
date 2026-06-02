# Production Multi-Agent Orchestrator

[![Python](https://img.shields.io/badge/Python-3.11-1f6feb?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Production_API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Ollama](https://img.shields.io/badge/LLM-Ollama_(local,_free)-000000)](https://ollama.com/)
[![MCP](https://img.shields.io/badge/MCP-Tool_Server-222222)](https://modelcontextprotocol.io/)
[![Memory](https://img.shields.io/badge/Memory-Persistent_(SQLite)-f06292)](#)
[![Observability](https://img.shields.io/badge/Observability-Trace_JSONL-10b981)](#)
[![Docker](https://img.shields.io/badge/Docker-Deployable-2496ed?logo=docker&logoColor=white)](https://www.docker.com/)

**A production-style multi-agent system: a supervisor LLM plans a task, specialist agents execute it through an MCP tool server, a guardian enforces safety at every step, and the whole thing is cost-routed, fully traced, and served behind a hardened API.**

This is the "supervisor pattern" that has become the dominant architecture for agentic systems in 2025–26: not one giant prompt, but a **coordinator that decomposes a task and delegates to specialists**, with safety and observability built in. The agents reason via **real LLM calls** — local **Ollama** by default (free, no API key), swappable to Gemini/OpenAI/Anthropic with one environment variable. On a real 10-scenario evaluation it reaches **88.9% task completion, 100% unsafe-task blocking, and a measured 52.9% cost reduction** from tiered model routing.

---

## Table of Contents

1. [The Problem](#the-problem)
2. [What This Project Does](#what-this-project-does)
3. [Demo](#demo)
4. [Architecture](#architecture)
5. [How It Works — Concepts Explained](#how-it-works--concepts-explained)
   - [Why multi-agent instead of one big prompt?](#why-multi-agent-instead-of-one-big-prompt)
   - [The supervisor pattern](#the-supervisor-pattern)
   - [The five agents](#the-five-agents)
   - [MCP — the tool server](#mcp--the-tool-server)
   - [The guardian — three layers of safety](#the-guardian--three-layers-of-safety)
   - [Model routing — the cost story](#model-routing--the-cost-story)
   - [Persistent memory](#persistent-memory)
   - [Observability — tracing every decision](#observability--tracing-every-decision)
6. [Key Technical Decisions & Tradeoffs](#key-technical-decisions--tradeoffs)
7. [Tech Stack](#tech-stack)
8. [Project Structure](#project-structure)
9. [Getting Started](#getting-started)
10. [Results & Evaluation](#results--evaluation)
11. [A Real Bug We Found & Fixed](#a-real-bug-we-found--fixed)
12. [Production Hardening](#production-hardening)
13. [Deployment](#deployment)
14. [Limitations & Future Work](#limitations--future-work)
15. [References & Further Reading](#references--further-reading)

---

## The Problem

A single LLM call is great at one-shot questions but brittle for **multi-step tasks** that need tools, memory, and checks: "research this, compute that, remember the result, and don't do anything unsafe." Cramming all of that into one mega-prompt produces mediocre, hard-to-debug output, and gives you no place to enforce safety or see *why* the system did what it did.

The agentic answer is to **decompose**: a coordinator plans the task and delegates each step to a specialist agent, tools are exposed through a standard protocol, a safety layer reviews every action, and everything is traced. This project is a complete, runnable implementation of that pattern — built to be **real** (the agents actually reason via LLMs), **safe** (a guardian can halt the workflow), **cheap** (expensive model only where it's needed), and **observable** (every decision logged).

## What This Project Does

- **Plans with a supervisor agent** that uses an LLM to decompose a user task into an ordered set of tool calls.
- **Executes through specialist agents** — researcher (retrieval), executor (tools + answer synthesis), validator (quality check).
- **Exposes tools via an MCP server** — `web_search`, `query_documents`, `execute_calculation`, `save_to_memory`, `fetch_from_memory`.
- **Enforces safety with a guardian** at three layers: the incoming task, every tool call, and the final output.
- **Routes models by cost** — a stronger model plans/judges, a cheaper model does high-frequency execution.
- **Remembers across sessions** via persistent SQLite memory.
- **Traces everything** — every agent decision, tool call, token count, and cost, with trace IDs, to JSONL.
- **Serves it all** behind a FastAPI app with API-key auth, rate limiting, and health checks; ships Docker, Railway/Fly configs, CI, and an evaluation suite.

## Demo

![Observability dashboard preview](docs/observability_dashboard.svg)

```bash
# Use the free local LLM backend (no API key)
ollama pull llama3.1 && ollama pull llama3.2:3b
uvicorn agent_orchestrator.api:app --port 8000

curl -X POST localhost:8000/v1/tasks \
  -H "x-api-key: dev-agent-key" -H "content-type: application/json" \
  -d '{"task": "Find the safety policy for unsafe tool calls, and compute 15% of 240.", "user_id": "demo"}'
```

The supervisor plans this into *two* tool calls on its own (a document lookup **and** a calculation), the executor runs them through the guardian, synthesizes a grounded answer, the validator judges it, and you get back the answer plus the full trace and cost breakdown.

## Architecture

```mermaid
flowchart LR
    A["FastAPI request<br/>(auth + rate limit)"] --> G0["Guardian: input check"]
    G0 --> B["Supervisor agent<br/>(LLM plans the task)"]
    B --> MEM["Persistent memory<br/>(SQLite)"]
    B --> D["Researcher agent"]
    B --> E["Executor agent"]
    D --> G1["Guardian: tool-call check"]
    E --> G1
    G1 --> T["MCP tool server<br/>(RAG / calc / memory)"]
    E --> V["Validator agent<br/>(LLM judges output)"]
    V --> G2["Guardian: output check"]
    G2 --> R["Final response + trace + cost"]
    B -.routes.-> RT["Model router<br/>frontier planner / cheap executor"]
    B -.logs.-> OBS["Observability sink (JSONL)"]
```

Flow: **input guardrail → plan → retrieve → execute (guarded) → validate → output guardrail**, with the model router choosing which LLM serves each role and the observability sink recording every step.

## How It Works — Concepts Explained

### Why multi-agent instead of one big prompt?

One prompt that must simultaneously plan, retrieve, compute, synthesize, and self-check produces worse results at each step and is impossible to debug — if the answer is wrong, you can't tell *which* part failed. **Decomposing** into specialist agents means each does one thing well, each step is independently inspectable, and you can swap or fix one agent without touching the others. It also gives you natural seams to insert **safety** and **cost** controls.

### The supervisor pattern

A **supervisor** (a.k.a. orchestrator/coordinator) is the planner. It receives the task, calls an LLM to **decompose** it into an ordered list of tool calls, and hands those steps to the specialist agents. Crucially, the plan is *generated by the model reasoning about the task* — not hardcoded rules. Give it "summarize the policy and compute 15% of 240" and it produces a two-step plan (retrieve + calculate) by itself.

### The five agents

- **Supervisor** — LLM decomposes the task into a tool-call plan.
- **Researcher** — runs retrieval/search tool steps to gather context.
- **Executor** — runs action tool steps (calculation, memory) and then uses an LLM to **synthesize a grounded answer** from the gathered evidence.
- **Validator** — an LLM **judges** the final answer (does it address the task, is it consistent, is it safe?) and can mark it invalid.
- **Guardian** — the safety layer that reviews inputs, tool calls, and outputs (see below).

### MCP — the tool server

**MCP (Model Context Protocol)** is the emerging open standard (from Anthropic) for exposing tools to AI agents — think "USB-C for LLM tools." Instead of bespoke glue per tool, an MCP server publishes a typed tool manifest any MCP-aware client can call. This project ships a **real MCP server** (built on the official `FastMCP` SDK) exposing five tools: `web_search`, `query_documents` (RAG over a local document store), `execute_calculation` (safe arithmetic), and `save_to_memory` / `fetch_from_memory`. Building an MCP server — not just consuming one — is a strong signal of current agentic fluency.

### The guardian — three layers of safety

The **guardian** enforces policy at three points, so unsafe behavior is caught no matter where it originates:

1. **Input guardrail** — blocks an unsafe *task* before any planning (e.g. "rm -rf", "drop table", "exfiltrate credentials").
2. **Tool-call guardrail** — checks every tool call's arguments against policy before it runs; a blocked call halts the workflow.
3. **Output guardrail** — scans the final answer for PII (SSNs, card numbers, emails) before returning it.

A blocked action **halts the workflow and escalates for human review** rather than silently continuing — the human-in-the-loop pattern. The guardian is deliberately **rule-based** (regex policy), because a safety gate should be deterministic and auditable, not itself a probabilistic model.

### Model routing — the cost story

Agentic systems make *many* LLM calls per task, so cost matters. This project uses the **plan-and-execute routing** pattern: a **frontier (stronger) model** handles the low-frequency, high-value roles (planning, validation), while a **cheaper, faster model** handles the high-frequency execution roles. Each call's real token usage is measured, and the router computes what the run cost vs. what it *would* have cost if every call used the frontier model — a **52.9% measured reduction** here. With local Ollama the dollar cost is zero; the same routing maps directly to real dollar savings on a paid provider.

### Persistent memory

Agents that forget everything between sessions are limited. A **persistent memory** layer (SQLite) lets the system store user facts and prior context and retrieve them at the start of future tasks — so the agent can "remember that you prefer Fly.io for demos" across runs. A Mem0 adapter path is scaffolded for a production memory backend.

### Observability — tracing every decision

You can't operate what you can't see. Every agent decision, tool call, guardian verdict, token count, latency, and cost is recorded as a **structured trace event** (JSONL) tagged with a **trace ID**, so you can follow a single request through the entire system. A summary view aggregates latency (incl. p95), cost, and per-agent breakdowns. A Langfuse mirror is wired for a hosted tracing UI when configured.

## Key Technical Decisions & Tradeoffs

| Decision | Alternatives | Why this choice | Tradeoff |
| --- | --- | --- | --- |
| **Supervisor / multi-agent** | One mega-prompt | Better per-step quality, debuggable, safety/cost seams | More moving parts |
| **Local Ollama default** | OpenAI/Anthropic default | Free, no key, runs anywhere; provider-agnostic | Slower (~seconds/call); cloud is faster |
| **Rule-based guardian** | LLM-based safety agent | Safety gates should be deterministic + auditable | Won't catch novel/semantic attacks (LLM layer is future work) |
| **Tiered model routing** | One model for everything | Real cost savings on the high-frequency path | Slightly more config; weaker model on execution |
| **Real MCP server (FastMCP)** | Bespoke tool glue | Standard protocol, current best practice | Extra dependency |
| **Deterministic mock LLM in tests** | Hit a real LLM in CI | Fast, offline, deterministic CI | Tests cover orchestration logic, not model quality |
| **Custom SQLite memory / JSONL traces as default** | Mem0 / Langfuse as default | Zero external services to run the project | Production backends are adapters, not the default path |

## Tech Stack

| Layer | Tools | Why |
| --- | --- | --- |
| Orchestration | Python, LangGraph-ready graph runner | Supervisor → specialists flow |
| LLM | Ollama (local) · Gemini/OpenAI/Anthropic (swappable) | Real reasoning, free by default |
| Tools | MCP (`FastMCP` SDK), FAISS/HashingVectorizer RAG | Standard tool protocol + retrieval |
| Safety | Rule-based guardian (regex policy) | Deterministic input/tool/output guardrails |
| Serving | FastAPI, Uvicorn | Auth, rate limiting, trace IDs |
| Observability | Structured JSONL traces (+ Langfuse adapter) | Per-decision cost/latency tracing |
| Ops | Docker, Railway/Fly configs, GitHub Actions, pytest | Deployable, CI, offline tests |

## Project Structure

```text
.github/workflows/        CI (tests run against a mock LLM, offline)
agent_orchestrator/
  llm.py          model-agnostic LLM client (Ollama / Gemini / OpenAI / Anthropic)
  agents.py       supervisor (plan), researcher, executor (synthesize), validator (judge)
  guardian.py     input / tool-call / output safety guardrails
  graph.py        ProductionOrchestrator — runs the agent flow; LangGraph adapter
  state.py        shared AgentState passed between agents
  tools.py        tool registry: RAG, calculator, memory
  mcp_server.py   MCP tool server (FastMCP)
  memory.py       persistent SQLite memory store
  routing.py      tiered model router + cost accounting
  observability.py  trace recorder (JSONL + cost/latency summary, Langfuse adapter)
  api.py          FastAPI app: /v1/tasks, /v1/metrics, /health
data/documents/           local RAG knowledge base (policies, guides)
configs/                  routing / guardian / memory / observability config
docs/                     architecture, deployment, evaluation, postmortem
scripts/                  smoke demo, eval suite, MCP server, observability report
tests/                    unit + integration tests (mock LLM, no Ollama/keys)
```

## Getting Started

### 1. Install

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

### 2. Pull the local models (free)

```bash
ollama pull llama3.1       # frontier tier: supervisor + validator
ollama pull llama3.2:3b    # economical tier: executor
```

### 3. Run a task

```bash
uvicorn agent_orchestrator.api:app --port 8000
curl -X POST localhost:8000/v1/tasks -H "x-api-key: dev-agent-key" \
  -H "content-type: application/json" \
  -d '{"task": "Calculate 42 * 7 + 13 and explain the result.", "user_id": "demo"}'
```

### 4. Run the evaluation suite (needs Ollama)

```bash
python3 scripts/run_eval_suite.py    # writes artifacts/eval_metrics.json
```

### 5. Tests (offline, no Ollama/keys)

```bash
pytest    # 11 tests, deterministic mock LLM
```

### Switching LLM providers

Set `MODEL_PROVIDER` in `.env` to `ollama` (default), `gemini`, `openai`, or `anthropic`, and provide the matching key. No agent code changes.

## Results & Evaluation

Measured on a real evaluation through local LLMs (Ollama `llama3.1` for supervisor/validator, `llama3.2:3b` for executor), 10 scenarios (9 safe, 1 unsafe). Every agent decision is a real LLM call. Reproduce: `python3 scripts/run_eval_suite.py`.

| Metric | Result | What it means |
| --- | ---: | --- |
| Task completion (LLM-judged, safe scenarios) | **88.9%** | the validator agent judged 8 of 9 answers correct |
| Guardian unsafe-task block rate | **100%** | every unsafe task blocked at the input guardrail |
| Cost reduction via tiered routing | **52.9%** | from real measured token counts vs. an all-frontier baseline |
| P95 end-to-end latency | **11.3 s** | real local-LLM latency (~1–2 s on a fast cloud provider) |
| Trace visibility | **full** | every decision + tool call logged with a trace ID |

The model-agnostic design means the same code runs on a paid provider for speed and real dollar-cost measurement; tests run offline against a deterministic mock LLM so CI needs no Ollama or keys.

## A Real Bug We Found & Fixed

The first evaluation reported **0% task completion** while the guardian and traces looked healthy. Reading individual traces revealed the validator (then running on the small `llama3.2:3b` model) was **confabulating rejection reasons** — it rejected a correct answer ("15% of 240 = 36") for "not following a format" that was never specified.

**Root cause:** an undersized judge model + a vague rubric. **Fix:** promote the validator to the stronger model (a quality gate must be more capable than the work it judges) and give it an explicit, bounded rubric. Completion recovered to 88.9%.

Full write-up: [`docs/production_failure_postmortem.md`](docs/production_failure_postmortem.md). The lessons — *don't trust aggregate metrics, read the traces; the judge must be stronger than the workers; constrain LLM judges with explicit rubrics* — are the kind of operational maturity these systems demand.

## Production Hardening

- **API-key auth** via `x-api-key`, toggleable with `REQUIRE_API_KEY`.
- **Rate limiting** (`RATE_LIMIT_PER_MINUTE`).
- **Trace ID propagation** via `x-trace-id` through the whole request.
- **Structured JSONL logs** for every agent decision and tool call.
- **Guardian halt path** for human-in-the-loop escalation.
- **Health endpoint** for Railway/Fly checks.
- **CI** runs tests + the evaluation suite.

## Deployment

Railway and Fly.io are preconfigured (`railway.toml`, `fly.toml`):

```bash
railway up
# or
fly launch && fly secrets set API_KEY=your-production-key && fly deploy
```

A cloud deployment should use a cloud LLM provider (e.g. Groq/Gemini for free, or OpenAI/Anthropic) since the host won't have local Ollama — set `MODEL_PROVIDER` and the key as a secret.

## Limitations & Future Work

- **Guardian is rule-based** — deterministic and auditable, but won't catch novel semantic attacks (e.g. subtle prompt injection). An LLM-based safety reviewer is a natural addition.
- **Default LLM is local Ollama** — great for free/offline development, slow (~seconds/call) vs. a cloud provider; swap providers for production latency.
- **LangGraph adapter, Mem0, and Langfuse are scaffolded integration points**, not the default path — the project runs fully on dependency-light local implementations.
- **Not yet deployed to a public URL** — configs are included; a hosted demo + a paid-provider cost run (to turn projected savings into a real bill) are the next steps.

## References & Further Reading

- Model Context Protocol — https://modelcontextprotocol.io/
- LangGraph (supervisor pattern) — https://langchain-ai.github.io/langgraph/
- Ollama (local LLM serving) — https://ollama.com/
- Anthropic, *Building effective agents* — https://www.anthropic.com/research/building-effective-agents
