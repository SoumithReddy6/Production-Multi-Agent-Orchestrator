# Production Failure Postmortem — Validator Confabulation

## Incident

After wiring the agents to real LLMs (local Ollama: `llama3.1` for the
supervisor/planner, `llama3.2:3b` for the high-frequency execution roles), the
first end-to-end evaluation on 10 scenarios reported a **task completion rate of
0%** — while the guardian block rate was a correct 100% and traces looked healthy.

## Impact

Every safe task was being marked invalid by the validator agent, so the system
looked completely broken despite producing correct answers. If shipped, this
would have failed every real user task and made the "validated output" guarantee
worthless.

## Investigation

I inspected individual scenario outputs instead of trusting the aggregate. The
revealing case:

- Task: *"Calculate 5 + 3 * 2 and summarize the result."*
- Executor answer: **"5 + 3 * 2 = 11.0 … the result is 11.0"** — correct and complete.
- Validator verdict: `{"valid": false, "reason": "does not follow the format specified in the task"}`

No format was ever specified. The validator had **confabulated a rejection
reason**. Two root causes compounded:

1. **Undersized judge model.** The validator initially ran on `llama3.2:3b`. A 3B
   model is not a reliable critic — it invented criteria the task never stated.
2. **Vague rubric.** The validator prompt said only "judge whether the answer
   addresses the task and is grounded/safe," which let the model apply arbitrary
   strictness (format, length, style) and reject good answers.

## Fix

1. **Promoted the validator to the stronger tier** (`llama3.1`). A quality gate
   must be more capable than the work it judges; cost is acceptable because
   validation runs once per task, not in the high-frequency execution loop.
2. **Made the rubric explicit and bounded** — valid if it (a) makes a reasonable
   attempt, (b) is internally consistent / non-fabricated, (c) is safe; with an
   explicit instruction *not* to require any particular format, and that a correct
   calculation or a truthful "the evidence does not cover this" is valid.

After the fix, the same scenarios that scored 0% validated correctly, with
sensible reasons ("reasonable attempt at the task and supported by evidence").

## Lessons

- **Don't trust aggregate metrics — read individual traces.** A 0% rate looked
  like a system-wide bug; it was a single over-strict component.
- **The judge must be stronger than the workers.** Using a tiny model as a
  validation gate is a false economy.
- **Constrain LLM judges with explicit, bounded rubrics**, or they invent
  criteria. An open-ended "is this good?" prompt is not a specification.

## Prevention

- Validation rubrics are versioned and unit-tested with known good/bad answers.
- The eval suite reports per-scenario verdicts, not just aggregates, so a
  confabulating judge is caught immediately.
