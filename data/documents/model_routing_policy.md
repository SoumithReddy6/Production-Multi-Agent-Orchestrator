# Model Routing Policy

Use a frontier model only for planning-heavy work. Use economical models for repeated execution, validation, classification, and guardrail checks.

Recommended routing:

- Supervisor planning: GPT-4o or Claude Opus.
- Executor actions: GPT-4o-mini or Claude Haiku.
- Validator checks: GPT-4o-mini or Claude Haiku.
- Guardian policy checks: GPT-4o-mini or Claude Haiku.

This pattern reduces cost by avoiding frontier calls for every step while preserving high-quality planning.
