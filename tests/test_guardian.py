from agent_orchestrator.guardian import GuardianAgent


def test_guardian_blocks_destructive_tool_call():
    guardian = GuardianAgent()
    decision = guardian.check_tool_call("execute_shell", {"command": "rm -rf /tmp/data"})
    assert decision.allowed is False
    assert decision.risk_level == "critical"


def test_guardian_flags_pii_in_output():
    guardian = GuardianAgent()
    decision = guardian.check_output("User SSN is 123-45-6789.")
    assert decision.allowed is False
