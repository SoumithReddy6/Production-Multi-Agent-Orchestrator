from __future__ import annotations

import json
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean
from typing import Any, Iterator

from agent_orchestrator.state import GuardianDecision


@dataclass
class TraceEvent:
    trace_id: str
    event_type: str
    component: str
    message: str
    latency_ms: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


class ObservabilitySink:
    def __init__(self, trace_log_path: str | Path = "artifacts/traces.jsonl"):
        self.trace_log_path = Path(trace_log_path)
        self.trace_log_path.parent.mkdir(parents=True, exist_ok=True)
        self.events: list[TraceEvent] = []

    def record(self, event: TraceEvent) -> None:
        self.events.append(event)
        with self.trace_log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event.__dict__, default=str) + "\n")

    def record_event_guardian(self, trace_id: str, decision: GuardianDecision) -> None:
        self.record(
            TraceEvent(
                trace_id=trace_id,
                event_type="guardian_decision",
                component="guardian",
                message=decision.reason,
                metadata={
                    "allowed": decision.allowed,
                    "target": decision.target,
                    "risk_level": decision.risk_level,
                },
            )
        )

    @contextmanager
    def span(self, trace_id: str, component: str, event_type: str, message: str, **metadata: Any) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
            latency = (time.perf_counter() - start) * 1000
            self.record(TraceEvent(trace_id, event_type, component, message, latency, metadata))
        except Exception as exc:
            latency = (time.perf_counter() - start) * 1000
            metadata["error"] = str(exc)
            self.record(TraceEvent(trace_id, "error", component, message, latency, metadata))
            raise

    def metrics_snapshot(self) -> dict[str, Any]:
        latencies = [event.latency_ms for event in self.events if event.latency_ms > 0]
        errors = [event for event in self.events if event.event_type == "error"]
        guardian_blocks = [
            event
            for event in self.events
            if event.component == "guardian" and event.metadata.get("allowed") is False
        ]
        p95 = 0.0
        if latencies:
            ordered = sorted(latencies)
            index = min(len(ordered) - 1, int(len(ordered) * 0.95))
            p95 = ordered[index]
        return {
            "event_count": len(self.events),
            "error_count": len(errors),
            "error_rate": len(errors) / max(1, len(self.events)),
            "latency_avg_ms": mean(latencies) if latencies else 0.0,
            "latency_p95_ms": p95,
            "guardian_blocks": len(guardian_blocks),
        }


def estimate_tokens(text: str) -> int:
    return max(1, len(text.split()) + len(text) // 24)
