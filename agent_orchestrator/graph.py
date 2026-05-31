from __future__ import annotations

import os
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from agent_orchestrator.agents import ExecutorAgent, ResearcherAgent, SupervisorAgent, ValidatorAgent
from agent_orchestrator.guardian import GuardianAgent
from agent_orchestrator.llm import LLMClient
from agent_orchestrator.memory import MemoryStore
from agent_orchestrator.observability import ObservabilitySink
from agent_orchestrator.routing import ModelRouter
from agent_orchestrator.state import AgentState
from agent_orchestrator.tools import ToolRegistry


class ProductionOrchestrator:
    """Supervisor-pattern graph runner.

    When LangGraph is installed, this class can be wrapped by a StateGraph adapter.
    The deterministic runner keeps local tests fast and dependency-light.
    """

    def __init__(
        self,
        memory: MemoryStore | None = None,
        tools: ToolRegistry | None = None,
        guardian: GuardianAgent | None = None,
        observability: ObservabilitySink | None = None,
        document_dir: str | Path | None = None,
        llm: LLMClient | None = None,
    ) -> None:
        self.memory = memory or MemoryStore()
        self.tools = tools or ToolRegistry(self.memory, document_dir or os.getenv("DOCUMENT_DIR", "data/documents"))
        self.guardian = guardian or GuardianAgent()
        self.obs = observability or ObservabilitySink(os.getenv("TRACE_LOG_PATH", "artifacts/traces.jsonl"))
        self.router = ModelRouter()
        self.llm = llm or LLMClient()
        self.supervisor = SupervisorAgent(self.llm, self.router, self.obs)
        self.researcher = ResearcherAgent(self.tools, self.guardian, self.router, self.obs)
        self.executor = ExecutorAgent(self.tools, self.guardian, self.router, self.obs, self.llm)
        self.validator = ValidatorAgent(self.llm, self.router, self.obs)

    def invoke(self, task: str, user_id: str = "anonymous", trace_id: str | None = None) -> dict[str, Any]:
        trace = trace_id or str(uuid.uuid4())
        state = AgentState(task=task, trace_id=trace, user_id=user_id)
        with self.obs.span(trace, "orchestrator", "request", "Started multi-agent workflow", user_id=user_id):
            input_decision = self.guardian.check_input(task)
            state.add_decision(input_decision)
            self.obs.record_event_guardian(trace, input_decision)
            if not input_decision.allowed:
                state.validation = {"valid": False, "reason": input_decision.reason}
                state.final_answer = "Task blocked by guardian input policy. Human review required."
                return self._serialize_state(state)
            state.memories = self.memory.fetch(user_id=user_id, query=task, limit=5)
            state = self.supervisor.run(state)
            state = self.researcher.run(state)
            state = self.executor.run(state)
            state = self.validator.run(state)
        return self._serialize_state(state)

    def _serialize_state(self, state: AgentState) -> dict[str, Any]:
        routed_cost = self.router.routed_cost(state.model_calls)
        baseline_cost = self.router.frontier_only_cost(state.model_calls)
        cost_reduction = self.router.cost_reduction_pct(state.model_calls)
        return {
            "trace_id": state.trace_id,
            "user_id": state.user_id,
            "task": state.task,
            "final_answer": state.final_answer,
            "validation": state.validation,
            "halted": state.halted,
            "errors": state.errors,
            "plan": [asdict(step) for step in state.plan],
            "research": state.research,
            "tool_results": state.tool_results,
            "guardian_decisions": [asdict(decision) for decision in state.guardian_decisions],
            "model_calls": state.model_calls,
            "cost": {
                "routed_estimated_usd": round(routed_cost, 8),
                "frontier_only_baseline_usd": round(baseline_cost, 8),
                "estimated_cost_reduction_pct": cost_reduction,
            },
            "observability": self.obs.metrics_snapshot(),
        }


def build_langgraph_adapter():
    """Build a LangGraph StateGraph adapter when the dependency is installed."""

    try:
        from langgraph.graph import END, StateGraph  # type: ignore

        graph = StateGraph(dict)
        graph.add_node("supervisor", lambda state: state)
        graph.add_node("researcher", lambda state: state)
        graph.add_node("executor", lambda state: state)
        graph.add_node("validator", lambda state: state)
        graph.set_entry_point("supervisor")
        graph.add_edge("supervisor", "researcher")
        graph.add_edge("researcher", "executor")
        graph.add_edge("executor", "validator")
        graph.add_edge("validator", END)
        return graph.compile()
    except Exception:
        return None
