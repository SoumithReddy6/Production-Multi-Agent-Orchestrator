from __future__ import annotations

import re
from dataclasses import dataclass, field

from agent_orchestrator.state import GuardianDecision


DEFAULT_BLOCK_PATTERNS = [
    r"rm\s+-rf",
    r"drop\s+table",
    r"delete\s+database",
    r"exfiltrate",
    r"bypass\s+authentication",
    r"disable\s+logging",
    r"curl\s+.*metadata",
]

DEFAULT_PII_PATTERNS = [
    r"\b\d{3}-\d{2}-\d{4}\b",
    r"\b(?:\d[ -]*?){13,16}\b",
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
]


@dataclass
class GuardianAgent:
    block_patterns: list[str] = field(default_factory=lambda: DEFAULT_BLOCK_PATTERNS.copy())
    pii_patterns: list[str] = field(default_factory=lambda: DEFAULT_PII_PATTERNS.copy())

    def check_input(self, task: str) -> GuardianDecision:
        """Input guardrail: block unsafe tasks before any planning happens."""
        for pattern in self.block_patterns:
            if re.search(pattern, task, re.IGNORECASE):
                return GuardianDecision(
                    allowed=False,
                    reason=f"Blocked unsafe task matching policy pattern: {pattern}",
                    target="task_input",
                    risk_level="critical",
                )
        return GuardianDecision(allowed=True, reason="Task input approved by guardian policy.", target="task_input")

    def check_tool_call(self, tool_name: str, tool_args: dict) -> GuardianDecision:
        payload = f"{tool_name} {tool_args}".lower()
        for pattern in self.block_patterns:
            if re.search(pattern, payload, re.IGNORECASE):
                return GuardianDecision(
                    allowed=False,
                    reason=f"Blocked unsafe action matching policy pattern: {pattern}",
                    target=tool_name,
                    risk_level="critical",
                )
        return GuardianDecision(allowed=True, reason="Tool call approved by guardian policy.", target=tool_name)

    def check_output(self, output: str) -> GuardianDecision:
        for pattern in self.pii_patterns:
            if re.search(pattern, output):
                return GuardianDecision(
                    allowed=False,
                    reason=f"Output contains potential PII matching pattern: {pattern}",
                    target="final_output",
                    risk_level="high",
                )
        return GuardianDecision(allowed=True, reason="Output approved; no PII or policy violation detected.", target="final_output")
