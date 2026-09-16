# Technical Plan: Hermes-Inspired Specialist Orchestration

## Decision

Build a thin orchestration layer on top of the existing `SubAgentManager` and
`run_loop`. Do not add a second loop or replace the graph engine.

## Architecture

```text
user turn
   -> specialist router (rules first, optional classifier fallback)
   -> leader loop / graph workflow
  -> specialist planner (structured task list)
  -> registry validation (name, tools, model, permissions)
  -> SubAgentManager.spawn_many()
  -> deterministic result collector
  -> synthesis/reviewer step
  -> final leader reply
```

### Components

0. `tini/subagents/router.py`
    - Detects high-confidence news, coding, analysis, and review intents with
       normalized keyword rules.
    - Returns a registered specialist plus confidence and reason, or `None` for
       ambiguous input.
    - Emits a routing event; it does not spawn workers.

1. `tini/subagents/specialists.py`
   - `SpecialistSpec` and `SpecialistRegistry`.
   - Built-in roles: `researcher`, `coder`, `analyst`, `reviewer`.
   - Registry is data-driven and can later load local `SKILL.md` metadata.

2. `tini/subagents/orchestrator.py`
   - Validates a bounded plan.
   - Converts specialist tasks into existing `SubAgentSpec` records.
   - Uses `spawn_many()` for independent tasks.
   - Collects results in task declaration order, regardless of completion order.
   - Returns partial results and structured failures.

3. `tini/subagents/prompts.py`
   - Planner and synthesizer contracts.
   - Require JSON plan output, evidence labels, and disagreement reporting.

4. Integration surface
   - Add one model-facing `orchestrate_specialists` tool behind the existing
     experimental flag.
   - Keep existing spawn tools unchanged for low-level/manual delegation.
   - Add a graph workflow only if the orchestration needs explicit parallel
     branches; otherwise the tool is the smaller integration point.
    - Add `route_to_specialist` so users do not need to name a specialist.

5. Observability
   - Emit parent events: plan, specialist_start/end, synthesis.
   - Persist parent orchestration metadata beside existing subagent records.
   - Record child usage in the existing usage ledger.

## Safety and Boundaries

- Maximum specialists per request: 4 initially.
- Maximum orchestration depth: 1.
- Specialist tool allowlists are intersected with the parent permissions.
- No specialist receives orchestration tools by default.
- Planner failure or invalid JSON falls back to the existing leader loop.
- High-confidence rules avoid a classifier call; ambiguous input falls back to
   the existing leader loop without spawning a worker.
- Synthesis failure returns successful worker findings with an explicit partial
  result rather than inventing a conclusion.

## Validation

- Unit tests for registry validation, tool intersection, deterministic ordering,
  partial failure, and planner fallback.
- Integration tests using a fake runner; no network/model key required.
- Existing subagent and graph test suites must remain unchanged and pass.
- Benchmark fan-out against sequential execution with four fake workers.
- Test routing precision for news, coding, analysis, review, and ambiguity.