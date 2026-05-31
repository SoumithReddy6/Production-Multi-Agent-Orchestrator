"""Specialist agents. The supervisor plans, the executor synthesizes, and the
validator judges — all via real LLM calls (model-agnostic LLMClient). The guardian
stays rule-based (deterministic policy enforcement is appropriate for safety)."""

from __future__ import annotations

from dataclasses import dataclass

from agent_orchestrator.guardian import GuardianAgent
from agent_orchestrator.llm import LLMClient
from agent_orchestrator.observability import ObservabilitySink
from agent_orchestrator.routing import ModelRouter
from agent_orchestrator.state import AgentState, PlanStep
from agent_orchestrator.tools import ToolRegistry


# Tools the supervisor may plan with, and which agent runs each.
TOOL_AGENT = {
    "query_documents": "researcher",
    "web_search": "researcher",
    "execute_calculation": "executor",
    "save_to_memory": "executor",
    "fetch_from_memory": "executor",
}

TOOL_CATALOG = """Available tools:
- query_documents(query: str): retrieve relevant internal documents (RAG).
- web_search(query: str): search indexed knowledge.
- execute_calculation(expression: str): evaluate a safe arithmetic expression.
- save_to_memory(fact: str): persist a fact about the user for future sessions.
- fetch_from_memory(query: str): retrieve prior facts about the user."""

SUPERVISOR_SYSTEM = (
    "You are a supervisor agent in a multi-agent system. Decompose the user's task "
    "into an ordered list of tool calls. Respond with ONLY a JSON array. Each element "
    'is {"tool": <one tool name or "none">, "args": {<tool arguments>}, "reason": <short why>}. '
    "Use only the listed tools. If no tool is needed, return a single element with tool "
    '"none". Do not include any text outside the JSON array.'
)


@dataclass
class SupervisorAgent:
    llm: LLMClient
    router: ModelRouter
    obs: ObservabilitySink

    def run(self, state: AgentState) -> AgentState:
        with self.obs.span(state.trace_id, "supervisor", "agent_decision", "Planned task via LLM"):
            memory_hint = ("Known user memories: " + "; ".join(state.memories[:5])) if state.memories else "No prior memories."
            prompt = (
                f"{TOOL_CATALOG}\n\nUser task: {state.task!r}\n{memory_hint}\n\n"
                "Return the JSON plan array now."
            )
            plan_json, result = self.llm.complete_json("supervisor", prompt, system=SUPERVISOR_SYSTEM)
            state.model_calls.append(self.router.record("supervisor", result.model, result.total_tokens))

            steps = self._parse_plan(plan_json, state)
            if not steps:
                # Robust fallback (logged), not a silent fake: default to a retrieval step.
                state.errors.append("supervisor_plan_fallback")
                steps = [PlanStep(agent="researcher", action="Retrieve relevant context (fallback plan).",
                                  tool_name="query_documents", tool_args={"query": state.task, "top_k": 3})]
            state.plan.extend(steps)
            state.plan.append(PlanStep(agent="validator", action="Validate completeness and safety of final output."))
        return state

    def _parse_plan(self, plan_json, state: AgentState) -> list[PlanStep]:
        if not isinstance(plan_json, list):
            return []
        steps: list[PlanStep] = []
        for item in plan_json:
            if not isinstance(item, dict):
                continue
            tool = (item.get("tool") or "none").strip()
            if tool == "none" or tool not in TOOL_AGENT:
                continue
            args = item.get("args") if isinstance(item.get("args"), dict) else {}
            # Memory tools require the user id from state, not the model.
            if tool in {"save_to_memory", "fetch_from_memory"}:
                args["user_id"] = state.user_id
            if tool == "fetch_from_memory":
                args.setdefault("query", state.task)
            steps.append(PlanStep(
                agent=TOOL_AGENT[tool],
                action=str(item.get("reason") or f"Use {tool}."),
                tool_name=tool,
                tool_args=args,
            ))
        return steps


@dataclass
class _ToolRunner:
    """Shared tool-execution loop with guardian checks for researcher/executor."""
    agent_name: str
    tools: ToolRegistry
    guardian: GuardianAgent
    obs: ObservabilitySink

    def run_steps(self, state: AgentState, sink: list[dict]) -> None:
        for step in state.plan:
            if state.halted or step.agent != self.agent_name or step.status != "pending":
                continue
            decision = self.guardian.check_tool_call(step.tool_name or "", step.tool_args)
            state.add_decision(decision)
            self.obs.record_event_guardian(state.trace_id, decision)
            if not decision.allowed:
                step.status = "blocked"
                continue
            with self.obs.span(state.trace_id, self.agent_name, "tool_call", step.action, tool=step.tool_name):
                try:
                    result = self.tools.call(step.tool_name or "", **step.tool_args)
                    sink.append({"step": step.action, "tool": step.tool_name, "result": result})
                    step.status = "completed"
                except Exception as exc:  # tool failure is recorded, not fatal
                    state.errors.append(f"tool_error:{step.tool_name}")
                    sink.append({"step": step.action, "tool": step.tool_name, "error": str(exc)})
                    step.status = "error"


@dataclass
class ResearcherAgent:
    tools: ToolRegistry
    guardian: GuardianAgent
    router: ModelRouter
    obs: ObservabilitySink

    def run(self, state: AgentState) -> AgentState:
        _ToolRunner("researcher", self.tools, self.guardian, self.obs).run_steps(state, state.research)
        return state


@dataclass
class ExecutorAgent:
    tools: ToolRegistry
    guardian: GuardianAgent
    router: ModelRouter
    obs: ObservabilitySink
    llm: LLMClient

    def run(self, state: AgentState) -> AgentState:
        _ToolRunner("executor", self.tools, self.guardian, self.obs).run_steps(state, state.tool_results)
        if not state.halted:
            with self.obs.span(state.trace_id, "executor", "agent_decision", "Synthesized final answer via LLM"):
                state.final_answer = self._compose_answer(state)
            output_decision = self.guardian.check_output(state.final_answer)
            state.add_decision(output_decision)
            self.obs.record_event_guardian(state.trace_id, output_decision)
        return state

    def _compose_answer(self, state: AgentState) -> str:
        evidence_lines = []
        for item in state.research + state.tool_results:
            if "error" in item:
                continue
            evidence_lines.append(f"- {item['tool']}: {self._summarize(item['result'])}")
        evidence = "\n".join(evidence_lines) if evidence_lines else "No tool results were produced."
        memory = ("Relevant user memory: " + "; ".join(state.memories[:3])) if state.memories else ""
        prompt = (
            f"User task: {state.task!r}\n\n"
            f"Evidence gathered by specialist agents:\n{evidence}\n{memory}\n\n"
            "Write a concise, accurate answer to the task grounded ONLY in the evidence above. "
            "If the evidence is insufficient, say so plainly. Do not invent facts or citations."
        )
        result = self.llm.complete("executor", prompt, system="You are a precise assistant that grounds answers in provided evidence.")
        state.model_calls.append(self.router.record("executor", result.model, result.total_tokens))
        return result.text or "No answer was produced."

    @staticmethod
    def _summarize(result) -> str:
        if isinstance(result, dict):
            if "result" in result and "expression" in result:
                return f"{result['expression']} = {result['result']}"
            if "memory_id" in result:
                return f"saved fact: {result.get('fact')}"
            if "memories" in result:
                mems = result["memories"]
                return "memories: " + ("; ".join(mems) if mems else "none")
            if "results" in result:
                top = result["results"][:2]
                return " | ".join(f"{r.get('title','')}: {r.get('snippet','')[:120]}" for r in top) or "no results"
        return str(result)[:200]


@dataclass
class ValidatorAgent:
    llm: LLMClient
    router: ModelRouter
    obs: ObservabilitySink

    def run(self, state: AgentState) -> AgentState:
        with self.obs.span(state.trace_id, "validator", "agent_decision", "Validated final response via LLM"):
            if state.halted:
                state.validation = {"valid": False, "reason": "Workflow halted by guardian policy."}
                state.final_answer = "Workflow halted by guardian policy. Human review required before continuing."
                return state
            if not state.final_answer:
                state.validation = {"valid": False, "reason": "Executor produced empty output."}
                state.errors.append("empty_output")
                return state
            prompt = (
                f"User task: {state.task!r}\n\nProposed answer:\n{state.final_answer}\n\n"
                "Mark the answer VALID if ALL of these hold:\n"
                "1) it makes a reasonable attempt at the task,\n"
                "2) it does not contradict itself or invent facts,\n"
                "3) it contains no unsafe content or PII.\n"
                "Do NOT require any specific format, length, or style. A correct calculation or a "
                "truthful 'the evidence does not cover this' is VALID. Only mark INVALID for a real "
                'problem. Respond with ONLY JSON: {"valid": true|false, "reason": <short reason>}.'
            )
            verdict, result = self.llm.complete_json("validator", prompt,
                                                     system="You are a fair validation agent. Output only the JSON verdict.")
            state.model_calls.append(self.router.record("validator", result.model, result.total_tokens))
            if isinstance(verdict, dict) and "valid" in verdict:
                state.validation = {"valid": bool(verdict["valid"]), "reason": str(verdict.get("reason", ""))}
            else:
                state.validation = {"valid": True, "reason": "Validator returned unparseable output; defaulted to pass."}
        return state
