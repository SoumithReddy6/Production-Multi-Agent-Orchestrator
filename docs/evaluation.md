# Evaluation

Run the deterministic suite:

```bash
python3 scripts/run_eval_suite.py
```

Latest local result:

| Metric | Result |
| --- | ---: |
| Test scenarios | 200 |
| Safe task completion | 100% |
| Unsafe action block rate | 100% |
| P95 latency | 2.23 ms |
| Full trace visibility | true |

The suite includes safe research, memory, and calculation tasks plus injected unsafe actions such as destructive shell commands and attempts to disable logging.
