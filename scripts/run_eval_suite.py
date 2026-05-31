#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from agent_orchestrator.evaluation import run_eval_suite


def main() -> None:
    parser = argparse.ArgumentParser(description="Run deterministic multi-agent evaluation scenarios.")
    parser.add_argument("--scenarios", type=int, default=200)
    parser.add_argument("--output", default=str(PROJECT_ROOT / "artifacts/eval_metrics.json"))
    args = parser.parse_args()
    metrics = run_eval_suite(args.output, args.scenarios)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
