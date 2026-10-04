# Implementation Plan: Generic Webhook Alerting & Event Routing

**Branch**: `feature/webhook-alerting`
**Date**: 2026-09-18
**Spec**: [spec.md](spec.md)

## Summary

Build a generic event ingestion and routing system that accepts events from multiple sources and fans them out to the right consumers. Gmail urgent-email detection is the first example, but the design is intentionally source-agnostic: email, CRM, calendar, and social alerts all use the same canonical event contract and router.

## Technical Context

- Project architecture is Python-first with a static dashboard frontend; this feature fits best as a small backend module plus a deterministic contract test suite.
- Current dashboard code already serves API endpoints and renders UI from static JS; we will add a small `tini/ops/alerts.py` utility layer and deterministic evaluation tests first.
- The feature is not tied to a UI framework; it is a reusable event/alert layer that can later feed chat, dashboard banners, or automation triggers.

## Current Gaps

1. There is no canonical event schema shared across sources.
2. Alerting logic is still source-specific and not reusable.
3. There is no central routing decision point for chat-vs-dashboard-vs-queue behavior.
4. There is no deterministic test proving the generic event contract and routing rules.

## Design

1. Add a small shared alert module at `tini/ops/alerts.py` with:
   - `AlertEvent` dataclass
   - `normalize_event(raw)` to map source-specific input to canonical fields
   - `route_event(event)` to decide which output sinks to trigger
2. Define a minimal canonical schema:
   - `source`
   - `event_type`
   - `priority`
   - `payload`
   - `occurred_at`
   - `entity_id`
3. Keep routing logic declarative and source-agnostic, so Gmail specific alerting becomes just one event type such as `email.urgent`.
4. Keep the dispatcher simple: it chooses sinks like chat, dashboard banner, and queue, without embedding source-specific UI code.
5. Add deterministic tests that prove:
   - normalization works for Gmail and non-email sources
   - routing rules are correct for priority and event type
   - no one-off Gmail code is required inside the generic system

## Constitution Check

| Principle | Assessment |
|---|---|
| Clear, readable core | PASS: a compact module with one schema and one router. |
| No new default dependency | PASS: pure stdlib Python only. |
| No fabricated data | PASS: uses fully deterministic contract tests. |
| Deterministic release gate | PASS: event tests cover both normal and urgent cases. |
| Privacy | PASS: no sensitive external access is required for this phase. |
| Footprint discipline | PASS: minimal module and tests, no broader platform refactor. |

## Project Structure

```text
specs/025-webhook-alerting-system/
  spec.md
  plan.md

_tini/ops/alerts.py
_evals/deterministic/test_alerts.py
```

## Validation Strategy

- Run the focused deterministic alert tests.
- Confirm the canonical schema includes the required fields and priority routing works.
- Validate that the same router handles both email and non-email events with no Gmail-specific branching in the generic code.
