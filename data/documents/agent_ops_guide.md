# Agent Operations Guide

The orchestrator should use a supervisor pattern rather than a single large agent. The supervisor decomposes the user task, selects specialist agents, tracks state, and hands validated work back to the API layer.

Specialist agents:

- Researcher: retrieve documents or search external sources.
- Executor: call approved tools and generate structured outputs.
- Validator: verify completeness, schema conformance, and factual support.
- Guardian: review every action and output for policy risk.

All tool calls must include a trace ID. Unsafe operations must be blocked before execution.
