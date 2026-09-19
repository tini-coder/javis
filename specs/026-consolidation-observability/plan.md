# Implementation Plan: Memory Consolidation Observability and Bounded Retry

**Branch**: `fix/consolidation-observability`
**Date**: 2026-09-19
**Spec**: [spec.md](spec.md)

## Summary

Replace consolidation's ambiguous integer-only result with a small structured outcome retained in process memory, cap each oldest-first model batch, and expose the latest safe status in the existing Memory > Consolidation view. SQLite remains the source of truth for facts, episodes, and pending chat rows; no failed row is marked complete.

## Technical Context

- `tini/memory/consolidation.py` currently selects every pending row and catches all exceptions with `return 0`.
- `Memory.maybe_consolidate()` is invoked after every successful response and already owns dashboard-visible agent state.
- `dashboard.collect()` currently exposes facts and pending row count only.
- Existing deterministic tests cover safe retry, but not observable outcome or bounded selection.

## Project Structure

```text
specs/026-consolidation-observability/
  spec.md
  plan.md
  tasks.md

tini/config.py
tini/memory/consolidation.py
tini/memory/__init__.py
tini/ops/dashboard.py
tini/ops/static/js/views.js
evals/deterministic/test_consolidation.py
evals/deterministic/test_dashboard_routes.py
```

## Design Decisions

1. Keep detailed failure state in the live `Memory` instance, not SQLite: it is operational telemetry, not durable user memory; a restart safely clears stale error state.
2. Return an outcome object internally; preserve existing notification shape only for successful fact writes so unrelated clients remain compatible.
3. Add `TINI_CONSOLIDATE_BATCH_ROWS` with a conservative default, capped to complete exchanges to avoid splitting a user/assistant pair.
4. Convert expected parse conditions into named safe errors; redact unexpected exception text before presentation.

## Validation Strategy

- Deterministic scripted-client tests for rate limit, invalid JSON, thinking-only response, zero-fact completion, batch ordering, and no data loss.
- Dashboard-state test for latest status/error and UI contract test for failure guidance.
- Focused pytest and lint; do not call an external provider or mutate the production backlog during tests.
