from __future__ import annotations

import os
import time
import uuid
from collections import defaultdict, deque
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field

from agent_orchestrator.graph import ProductionOrchestrator


class TaskRequest(BaseModel):
    task: str = Field(..., min_length=3)
    user_id: str = "anonymous"


class TaskResponse(BaseModel):
    trace_id: str
    final_answer: str
    validation: dict
    halted: bool
    cost: dict
    guardian_decisions: list[dict]


class SimpleRateLimiter:
    def __init__(self, max_per_minute: int = 60):
        self.max_per_minute = max_per_minute
        self.requests: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.time()
        window = self.requests[key]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= self.max_per_minute:
            raise HTTPException(status_code=429, detail="Rate limit exceeded")
        window.append(now)


app = FastAPI(
    title="Production Multi-Agent Orchestrator",
    version="0.1.0",
    description="Supervisor-pattern multi-agent system with MCP tools, memory, guardian governance, observability, and production API hardening.",
)
orchestrator = ProductionOrchestrator()
rate_limiter = SimpleRateLimiter(int(os.getenv("RATE_LIMIT_PER_MINUTE", "60")))


def verify_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    expected = os.getenv("API_KEY", "dev-agent-key")
    if os.getenv("REQUIRE_API_KEY", "true").lower() == "true" and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@app.middleware("http")
async def trace_middleware(request: Request, call_next):
    trace_id = request.headers.get("x-trace-id", str(uuid.uuid4()))
    request.state.trace_id = trace_id
    response = await call_next(request)
    response.headers["x-trace-id"] = trace_id
    return response


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "production-multi-agent-orchestrator"}


@app.post("/v1/tasks", response_model=TaskResponse, dependencies=[Depends(verify_api_key)])
def run_task(payload: TaskRequest, request: Request) -> dict:
    client = request.client.host if request.client else "unknown"
    rate_limiter.check(client)
    trace_id = getattr(request.state, "trace_id", str(uuid.uuid4()))
    result = orchestrator.invoke(payload.task, user_id=payload.user_id, trace_id=trace_id)
    return {
        "trace_id": result["trace_id"],
        "final_answer": result["final_answer"],
        "validation": result["validation"],
        "halted": result["halted"],
        "cost": result["cost"],
        "guardian_decisions": result["guardian_decisions"],
    }


@app.get("/v1/metrics", dependencies=[Depends(verify_api_key)])
def metrics() -> dict:
    return orchestrator.obs.metrics_snapshot()
