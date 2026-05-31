#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    """Simulate plan-and-execute economics for high-frequency executor calls."""

    frontier_cost = 0.015
    cheap_cost = 0.0006
    tokens_per_call = 500
    supervisor_calls = 1
    economical_calls = 20
    total_calls = supervisor_calls + economical_calls

    baseline = total_calls * tokens_per_call / 1000 * frontier_cost
    routed = supervisor_calls * tokens_per_call / 1000 * frontier_cost
    routed += economical_calls * tokens_per_call / 1000 * cheap_cost
    reduction = (baseline - routed) / baseline * 100

    report = {
        "scenario": "one frontier planning call plus twenty economical execution/validation/guardian calls",
        "frontier_only_baseline_usd": round(baseline, 6),
        "routed_plan_execute_usd": round(routed, 6),
        "estimated_cost_reduction_pct": round(reduction, 2),
        "assumptions": {
            "frontier_cost_per_1k_tokens": frontier_cost,
            "economical_cost_per_1k_tokens": cheap_cost,
            "tokens_per_call": tokens_per_call,
            "supervisor_calls": supervisor_calls,
            "economical_calls": economical_calls,
        },
    }
    output = Path(__file__).resolve().parents[1] / "artifacts/cost_routing_simulation.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
