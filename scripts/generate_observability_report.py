#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    traces = root / "artifacts/traces.jsonl"
    events = []
    if traces.exists():
        events = [json.loads(line) for line in traces.read_text(encoding="utf-8").splitlines() if line.strip()]
    components = {}
    for event in events:
        component = event.get("component", "unknown")
        components.setdefault(component, 0)
        components[component] += 1
    report = {
        "event_count": len(events),
        "component_counts": components,
        "trace_log": str(traces),
    }
    output = root / "artifacts/observability_report.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
