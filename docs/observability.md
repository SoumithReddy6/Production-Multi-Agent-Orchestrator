# Observability

Every workflow emits trace events into `artifacts/traces.jsonl`.

Tracked fields:

- `trace_id`
- `component`
- `event_type`
- `message`
- `latency_ms`
- guardian decision metadata
- model routing cost estimates

Generate a lightweight report:

```bash
python3 scripts/generate_observability_report.py
```

Dashboard preview:

![Observability dashboard](observability_dashboard.svg)
