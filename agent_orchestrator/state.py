from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


AgentName = Literal["supervisor", "researcher", "executor", "validator", "guardian"]


@dataclass
class PlanStep:
    agent: AgentName
    action: str
    tool_name: str | None = None
    tool_args: dict[str, Any] = field(default_factory=dict)
    status: str = "pending"


@dataclass
class GuardianDecision:
    allowed: bool
    reason: str
    target: str
    risk_level: str = "low"


@dataclass
class AgentState:
    task: str
    trace_id: str
    user_id: str = "anonymous"
    memories: list[str] = field(default_factory=list)
    plan: list[PlanStep] = field(default_factory=list)
    research: list[dict[str, Any]] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    guardian_decisions: list[GuardianDecision] = field(default_factory=list)
    final_answer: str = ""
    validation: dict[str, Any] = field(default_factory=dict)
    halted: bool = False
    errors: list[str] = field(default_factory=list)
    model_calls: list[dict[str, Any]] = field(default_factory=list)

    def add_decision(self, decision: GuardianDecision) -> None:
        self.guardian_decisions.append(decision)
        if not decision.allowed:
            self.halted = True
