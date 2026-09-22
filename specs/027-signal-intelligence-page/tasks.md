---
description: "Task list for the Signal Intelligence page"
---

# Tasks: Signal Intelligence Page

**Input**: Design documents from `/specs/027-signal-intelligence-page/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/signal-intelligence-api.md`, and `quickstart.md`.

**Organization**: Tasks are grouped by user story so each increment can be implemented and validated independently.

**Spec update note**: The feature now has Research and Discover modes. Regenerate this task list before the next implementation pass so Discover mode, optional query validation, region/category scope, and Hot Opportunities are represented explicitly.

## Phase 1: Setup

**Purpose**: Prepare the existing dashboard surfaces for a new CRM sub-route without adding a frontend framework or dependency.

- [X] T001 Add the Signal Intelligence route/title and navigation placeholder in `tini/ops/static/js/main.js` and `tini/ops/static/index.html`.
- [X] T002 [P] Add the focused test module skeleton in `tests/test_signal_intelligence.py` and deterministic contract skeleton in `evals/deterministic/test_signal_intelligence_page.py`.
- [ ] T003 [P] Add the feature's test fixture factory and canonical sample run data in `tests/fixtures/signal_intelligence.py` without touching real `.tini/` runtime state.

## Phase 2: Foundational

**Purpose**: Establish the shared canonical signal, persistence, auth, and API helpers required by every story.

- [X] T004 Define the SQLite tables, indexes, and idempotent migration path for research runs, raw signals, demand clusters, opportunities, product matches, content opportunities, and evidence in `tini/db.py`.
- [X] T005 Implement canonical signal validation, deterministic fingerprinting, safe source-access states, and duplicate grouping in `tini/ops/signal_intelligence.py`.
- [X] T006 Implement run lifecycle persistence (`queued`, `running`, `completed`, `partial`, `failed`) and safe per-source limitation messages in `tini/ops/signal_intelligence.py`.
- [X] T007 [P] Add read/write permission checks and route registration scaffolding for `/api/signal-intelligence/*` in `tini/ops/dashboard.py`.
- [X] T008 [P] Add foundational unit tests for signal validation, duplicate fingerprints, run transitions, restricted evidence, and partial-source failure in `tests/test_signal_intelligence.py`.
- [X] T009 Add deterministic API contract assertions for auth boundaries, safe errors, no secret/raw-provider leakage, and the documented endpoint paths in `evals/deterministic/test_signal_intelligence_page.py`.

**Checkpoint**: Canonical records can be seeded and read safely; no UI story should depend on a connector or network call.

## Phase 3: User Story 1 - Run Research and View Opportunity Overview (Priority: P1) MVP

**Goal**: Let an operator start a focused research run and see honest summary metrics plus ranked opportunities.

**Independent Test**: Seed a completed and a partial run, open `#crm/signals`, verify metrics/opportunity cards/source coverage, submit a valid topic, and verify a queued run is returned without duplicate active runs.

### Tests for User Story 1

- [X] T010 [P] [US1] Add seeded overview and run-creation tests for metrics, active-run deduplication, empty query validation, and partial source coverage in `tests/test_signal_intelligence.py`.
- [X] T011 [P] [US1] Add dashboard route/UI contract tests for `#crm/signals`, overview payload keys, first-run state, loading state, and stale/partial labels in `evals/deterministic/test_signal_intelligence_page.py`.

### Implementation for User Story 1

- [X] T012 [US1] Implement overview aggregation with signal, cluster, high-intent, opportunity, freshness, and source-coverage metrics in `tini/ops/signal_intelligence.py`.
- [X] T013 [US1] Implement `GET /api/signal-intelligence/overview` and `POST /api/signal-intelligence/runs` using the documented response/error contract in `tini/ops/dashboard.py`.
- [X] T014 [US1] Implement the `#crm/signals` overview renderer with first-run, loading, partial, stale, empty, and recoverable-error states in `tini/ops/static/js/views.js`.
- [X] T015 [US1] Add the research topic form, source selection, duplicate-submit guard, run status refresh, metric cards, ranked opportunity list, and source coverage display in `tini/ops/static/js/views.js`.
- [X] T016 [US1] Wire the Signals navigation entry and legacy/default CRM route behavior without changing existing CRM Overview, Scan, or Leads routes in `tini/ops/static/index.html` and `tini/ops/static/js/main.js`.

**Checkpoint**: User Story 1 is a demoable MVP with seeded canonical data and no external connector requirement.

## Phase 4: User Story 2 - Inspect a Demand Cluster (Priority: P1)

**Goal**: Let the operator understand one cluster across WHAT, WHY, BUY, WHEN, ACTION and verify its evidence.

**Independent Test**: Open a seeded cluster from the overview, inspect the detail view, and open at least one evidence reference while seeing confidence and limitations.

### Tests for User Story 2

- [ ] T017 [P] [US2] Add cluster-detail tests for intent taxonomy, score components, conflicting evidence, inaccessible evidence, and stable provenance in `tests/test_signal_intelligence.py`.
- [ ] T018 [P] [US2] Add API/UI contract assertions for `GET /api/signal-intelligence/clusters/{cluster_id}` and the WHAT/WHY/BUY/WHEN/ACTION sections in `evals/deterministic/test_signal_intelligence_page.py`.

### Implementation for User Story 2

- [ ] T019 [US2] Implement cluster aggregation, intent breakdown, trend observation, confidence rationale, and evidence relationship loading in `tini/ops/signal_intelligence.py`.
- [X] T020 [US2] Implement `GET /api/signal-intelligence/runs/{run_id}` and `GET /api/signal-intelligence/clusters/{cluster_id}` with bounded evidence payloads in `tini/ops/dashboard.py`.
- [X] T021 [US2] Add cluster detail drawer/page, score-factor explanations, trend window, evidence list, restricted/deleted source states, and return navigation in `tini/ops/static/js/views.js`.
- [X] T022 [US2] Add overview-to-cluster navigation and source-reference interaction without exposing raw restricted content in `tini/ops/static/js/views.js`.

**Checkpoint**: Every ranked opportunity is explainable through visible factors or an explicit limitation.

## Phase 5: User Story 3 - Filter and Compare Opportunities (Priority: P2)

**Goal**: Make the loaded opportunity set operational through consistent filter, sort, count, and empty-state behavior.

**Independent Test**: Apply intent and trend filters, sort by confidence and recency, verify counts/order, and reset to the unfiltered run without a page reload.

### Tests for User Story 3

- [ ] T023 [P] [US3] Add pure filtering/sorting tests covering intent, trend, source, audience, category, confidence, monetization, stable ties, and no-result reset in `tests/test_signal_intelligence.py`.
- [X] T024 [P] [US3] Add deterministic UI contract assertions for filter controls, sort options, result counts, and reset behavior in `evals/deterministic/test_signal_intelligence_page.py`.

### Implementation for User Story 3

- [ ] T025 [US3] Implement bounded opportunity query/filter/sort helpers and explicit time-window metadata in `tini/ops/signal_intelligence.py`.
- [X] T026 [US3] Add filter and sort controls, active-filter summary, result count, no-result state, and reset action in `tini/ops/static/js/views.js`.
- [X] T027 [US3] Preserve current run/cluster context across refreshes and ensure narrow viewport layout remains readable in `tini/ops/static/js/views.js` and the existing dashboard stylesheet.

**Checkpoint**: Users can reduce a large result set without losing provenance or research context.

## Phase 6: User Story 4 - Save Content and Affiliate Actions (Priority: P2)

**Goal**: Convert a qualified opportunity into explicit, provenance-linked content and product actions.

**Independent Test**: Save a content opportunity and inspect a verified/unverified product match; confirm both retain the originating cluster, evidence summary, and source date.

### Tests for User Story 4

- [X] T028 [P] [US4] Add action persistence tests for content opportunity creation, product verification states, duplicate action prevention, and rejected unverified monetization in `tests/test_signal_intelligence.py`.
- [X] T029 [P] [US4] Add deterministic contract assertions for content/product action payloads and safe ineligible-action errors in `evals/deterministic/test_signal_intelligence_page.py`.

### Implementation for User Story 4

- [X] T030 [US4] Implement content opportunity and product match persistence with cluster/evidence linkage and verification-state validation in `tini/ops/signal_intelligence.py`.
- [X] T031 [US4] Implement `POST /api/signal-intelligence/clusters/{cluster_id}/content` and the opportunity product-match read/action contract in `tini/ops/dashboard.py`.
- [X] T032 [US4] Add content brief save flow, product-match panel, verification labels, and explicit user confirmation for actions in `tini/ops/static/js/views.js`.

**Checkpoint**: The page creates inspectable work items without publishing content, enrolling affiliates, or claiming revenue.

## Phase 7: User Story 5 - CRM Lead Handoff (Priority: P2)

**Goal**: Hand an eligible high-intent opportunity to the existing CRM while preserving source provenance.

**Independent Test**: Handoff a seeded eligible opportunity, verify the CRM record link and originating cluster, then reject an ineligible opportunity without creating a record.

### Tests for User Story 5

- [X] T033 [P] [US5] Add CRM handoff tests for eligibility threshold, idempotency, originating cluster/evidence linkage, and denied/unverified actions in `tests/test_signal_intelligence.py`.
- [X] T034 [P] [US5] Add deterministic endpoint/UI contract assertions for the handoff response and failure states in `evals/deterministic/test_signal_intelligence_page.py`.

### Implementation for User Story 5

- [X] T035 [US5] Implement eligible-opportunity validation and idempotent CRM handoff linkage in `tini/ops/signal_intelligence.py` using the existing CRM lead contract.
- [X] T036 [US5] Implement `POST /api/signal-intelligence/opportunities/{opportunity_id}/handoff` with permission checks and safe conflict/error responses in `tini/ops/dashboard.py`.
- [X] T037 [US5] Add CRM handoff action, confirmation, success link, and ineligible/duplicate error states in `tini/ops/static/js/views.js`.

**Checkpoint**: A research insight can enter CRM without losing the evidence that justified it.

## Phase 8: Polish and Cross-Cutting Validation

**Purpose**: Validate the complete page against the repository's quality gates and documented quickstart.

- [ ] T038 [P] Add route/payload regression coverage to `evals/deterministic/test_dashboard_routes.py` for all public Signal Intelligence endpoints.
- [ ] T039 [P] Review all Signal Intelligence user-facing copy and icons in `tini/ops/static/index.html`, `tini/ops/static/js/main.js`, and `tini/ops/static/js/views.js` for the no-emoji UI rule and accessibility labels.
- [X] T040 Run the focused commands from `specs/027-signal-intelligence-page/quickstart.md` and record any deviations in the feature notes.
- [ ] T041 Run `make gate` and resolve only feature-related failures before implementation is considered complete.

## Dependencies & Execution Order

### Phase Dependencies

- Phase 1 has no code dependencies and can begin immediately.
- Phase 2 depends on Phase 1 and blocks all user stories.
- Phase 3 (US1) depends on Phase 2 and is the MVP checkpoint.
- Phase 4 (US2) depends on US1 overview navigation and shared cluster persistence.
- Phase 5 (US3) depends on the US1 opportunity list and US2 opportunity payload.
- Phase 6 (US4) depends on US2 evidence linkage and opportunity records.
- Phase 7 (US5) depends on US4 opportunity/action records and existing CRM behavior.
- Phase 8 depends on the stories selected for delivery.

### Parallel Opportunities

- T002 and T003 can run in parallel after the route placeholder is understood.
- T007 and T008 can run in parallel during foundational work; T009 follows route scaffolding.
- Within each story, the listed test tasks can run in parallel with each other before implementation.
- T038 and T039 can run in parallel after story implementation; T040 and T041 remain final validation gates.

## Implementation Strategy

### MVP First

1. Complete Phase 1 and Phase 2.
2. Implement User Story 1 only.
3. Seed deterministic data and validate `#crm/signals` manually.
4. Stop at the MVP checkpoint and review before adding cluster actions.

### Incremental Delivery

1. US1 delivers the overview and repeatable research-run surface.
2. US2 adds explainability and evidence, which is required before monetization actions are trustworthy.
3. US3 adds operational filtering and comparison.
4. US4 adds content and affiliate actions.
5. US5 adds CRM handoff.
6. Run the final deterministic and full gate validation.

### Story Traceability

- US1: FR-001, FR-002, FR-003, FR-011, FR-019
- US2: FR-004, FR-005, FR-006, FR-007, FR-012, FR-013, FR-017, FR-018, FR-020
- US3: FR-009, FR-010, NFR-001, NFR-002
- US4: FR-014, FR-015, NFR-003
- US5: FR-016, NFR-004, NFR-005