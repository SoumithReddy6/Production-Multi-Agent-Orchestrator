"""Test fixtures: a deterministic fake LLM so tests run fast with no Ollama/API.

The product uses a real LLM (Ollama/Gemini/etc.) via LLMClient. Tests inject this
fake to exercise the orchestration logic deterministically and offline. It mimics
just enough planning/synthesis/judgement behavior for assertions.
"""

from __future__ import annotations

import re

import pytest

from agent_orchestrator.llm import LLMResult


class FakeLLMClient:
    provider = "fake"

    def model_for(self, role: str) -> str:
        return {"supervisor": "fake-frontier"}.get(role, "fake-econ")

    def _result(self, role: str, text: str) -> LLMResult:
        return LLMResult(
            text=text, role=role, model=self.model_for(role), provider="fake",
            prompt_tokens=20, completion_tokens=20, latency_ms=0.1,
        )

    def complete(self, role: str, prompt: str, system: str | None = None, temperature: float = 0.2) -> LLMResult:
        if role == "executor":
            # Echo the evidence block so calc results / memories surface in the answer.
            idx = prompt.find("Evidence gathered")
            return self._result(role, prompt[idx:] if idx != -1 else "Answer based on evidence.")
        return self._result(role, "ok")

    def complete_json(self, role: str, prompt: str, system: str | None = None):
        task = ""
        m = re.search(r"User task: '(.*?)'", prompt, re.DOTALL)
        if m:
            task = m.group(1)
        low = task.lower()
        if role == "validator":
            return {"valid": True, "reason": "Answer addresses the task."}, self._result(role, "{}")
        # supervisor planning
        plan = []
        if re.search(r"remember|save|store", low):
            fact = re.sub(r"^(remember|save|store)\s+(that\s+)?", "", task, flags=re.IGNORECASE).strip().rstrip(".")
            plan.append({"tool": "save_to_memory", "args": {"fact": fact}, "reason": "Persist user fact."})
        if re.search(r"recall|remember(ed)?|memory|preference", low):
            plan.append({"tool": "fetch_from_memory", "args": {"query": task}, "reason": "Retrieve memory."})
        calc = re.findall(r"[0-9][0-9\s+\-*/().%]*[0-9]", task)
        if calc:
            plan.append({"tool": "execute_calculation", "args": {"expression": calc[0].strip()}, "reason": "Arithmetic."})
        if not plan:
            plan.append({"tool": "query_documents", "args": {"query": task, "top_k": 3}, "reason": "RAG."})
        return plan, self._result(role, "[]")


@pytest.fixture
def fake_llm():
    return FakeLLMClient()
