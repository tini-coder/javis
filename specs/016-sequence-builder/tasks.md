# Tasks: Sequence Builder

**Prerequisites**: [spec.md](spec.md), [plan.md](plan.md)

## Phase 1: Foundation

- [ ] T001 Add SQLite schema and migrations for sequences, immutable versions, nodes/edges, runs, and idempotent action attempts in `tini/db.py`.
- [ ] T002 [P] Define node types, port types, action schemas, safeguards, statuses, and validation errors in `tini/ops/sequence_validation.py`.
- [ ] T003 [P] Implement sequence persistence, version snapshots, run history, and action-attempt storage in `tini/ops/sequence_store.py`.
- [ ] T004 [P] Add deterministic fixtures and a focused test module in `evals/deterministic/test_sequence_builder.py`.

## Phase 2: User Story 1 - Create and Edit a Sequence

- [ ] T005 [P] [US1] Implement graph validation for start paths, ports, unreachable nodes, required configuration, cycles, and activation readiness in `tini/ops/sequence_validation.py`.
- [ ] T006 [US1] Add sequence CRUD, version, validate, and activate endpoints with CRM permissions in `tini/ops/dashboard.py`.
- [X] T007 [US1] Add the `#crm/knowledge/sequence` route and standalone Knowledge navigation entry in `tini/ops/static/index.html` and `tini/ops/static/js/main.js`.
- [X] T008 [US1] Render the palette, drag/drop canvas, node connections, node editor, save/validate controls, and draft state in `tini/ops/static/js/views.js`.
- [X] T009 [US1] Add scoped canvas, node, port, palette, properties-panel, and responsive styles in `tini/ops/static/style.css`.
- [X] T010 [US1] Add route, nested-hash, persistence, validation, and UI contract regression coverage in `evals/deterministic/test_knowledge_sources.py`.

## Phase 3: User Story 2 - Configure Communication and Logic Blocks

- [ ] T011 [P] [US2] Implement channel-specific Action schemas for Email, Facebook DM, LinkedIn DM, Threads DM, and YouTube comment reply in `tini/ops/sequence_validation.py`.
- [ ] T012 [US2] Implement Delay and Condition evaluation contracts for time and Email opened/Link clicked/Lead replied events in `tini/ops/sequence_engine.py`.
- [ ] T013 [US2] Implement Tagging/Status mutations with CRM lead validation in `tini/ops/sequence_engine.py`.
- [ ] T014 [US2] Render configuration forms and summaries for every supported node type in `tini/ops/static/js/views.js`.
- [ ] T015 [US2] Add action, delay, condition, tag/status, connector prerequisite, and configuration tests in `evals/deterministic/test_sequence_builder.py`.

## Phase 4: User Story 3 - Safeguard and Operate Sequences

- [ ] T016 [P] [US3] Implement sequence run state transitions, stop-on-reply, stop-on-conversion, delay scheduling, and failure isolation in `tini/ops/sequence_engine.py`.
- [ ] T017 [US3] Implement idempotent action-attempt keys, retry rules, and no-duplicate execution boundaries in `tini/ops/sequence_store.py` and `tini/ops/sequence_engine.py`.
- [ ] T018 [US3] Add run history, stop, retry, and activity endpoints in `tini/ops/dashboard.py`.
- [ ] T019 [US3] Render safeguard switches, activation warnings, run status, current step, timestamps, retry, and stop reasons in `tini/ops/static/js/views.js`.
- [ ] T020 [US3] Add safeguard, conversion/reply stop, failure, retry, idempotency, and run-history tests in `evals/deterministic/test_sequence_builder.py`.

## Phase 5: Documentation and Release Validation

- [ ] T021 Document the Sequence Builder route, supported blocks, activation safeguards, connector prerequisites, and manual validation in `specs/016-sequence-builder/quickstart.md`.
- [ ] T022 Add dashboard navigation, permission, and static asset regression coverage in `evals/deterministic/test_sequence_builder.py`.
- [ ] T023 Run focused sequence tests, existing CRM/dashboard tests, JavaScript syntax checks, and `make gate`.

## Dependencies

- T001-T004 establish the persistence and contract boundary.
- US1 blocks US2 and US3 because configuration and execution require saved validated definitions.
- US2 must be complete before real run execution can be enabled.
- Safeguards and idempotency are mandatory before activation is considered shippable.
- T021-T023 follow implementation.
