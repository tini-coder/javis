# Implementation Plan: Sequence Builder

**Branch**: `016-sequence-builder` | **Date**: 2026-09-16 | **Spec**: [spec.md](spec.md)

## Summary

Add a dedicated `#crm/knowledge/sequence` child page with a no-build visual automation canvas. Operators compose typed nodes and edges, edit node configuration in a properties panel, validate and version definitions, and inspect run history. Sequence execution is isolated from the existing internal Graph engine and uses explicit safeguards plus idempotent action attempts.

## Technical Context

- Python 3.11+, existing stdlib HTTP dashboard, plain static JavaScript/CSS.
- SQLite `.tini/state.db` for sequence definitions, immutable versions, runs, and action attempts.
- Existing CRM auth/permissions and connector health checks are reused.
- No new default frontend dependency; canvas drag/connect behavior is implemented with pointer events and DOM/SVG already used by the dashboard.
- External delivery adapters are capability boundaries; activation validates their availability before execution.

## Architecture

- `tini/ops/sequence_store.py`: sequence persistence, versions, runs, and idempotency records.
- `tini/ops/sequence_validation.py`: node schemas, port compatibility, graph validation, and activation rules.
- `tini/ops/sequence_engine.py`: run state transitions, safeguards, delay scheduling contract, and action-attempt boundaries.
- `tini/db.py`: additive schema and indexes.
- `tini/ops/dashboard.py`: permission-guarded sequence CRUD, validation, activation, and run-history routes.
- `tini/ops/static/js/views.js`: Sequence Builder view, palette, canvas, node editor, safeguards, validation, and history.
- `tini/ops/static/style.css`: scoped canvas/node/panel styles.
- `evals/deterministic/test_sequence_builder.py`: graph validation, versioning, safeguards, idempotency, permissions, and UI contract tests.

## UI Contract

The page is a three-region work surface: left node palette, central canvas, right configuration/history panel. It sits under Knowledge navigation but has its own route and no CRM Scan/Lead/Knowledge sub-tabs. The first viewport must show sequence name/status, Save/Validate/Activate controls, safeguard switches, and the connected node graph.

## Validation

- Focused deterministic sequence tests before UI work is accepted.
- `node --check` for changed static JavaScript.
- Dashboard route and permission tests.
- Manual validation with a five-node sequence, invalid-node validation, stop-on-reply/conversion simulation, retry/idempotency, and reload persistence.
