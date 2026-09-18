---

description: "Implementation tasks for the Knowledge Source Brain feature"
---

# Tasks: Knowledge Source Brain

**Input**: Design documents from `/specs/012-knowledge-source-brain/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/knowledge-source-dashboard.md](contracts/knowledge-source-dashboard.md), and [quickstart.md](quickstart.md)

**Tests**: Deterministic tests are included because the constitution requires regression coverage for shared memory and dashboard behavior.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Establish the knowledge package and deterministic test surface without changing runtime behavior.

- [X] T001 Create the `tini/memory/knowledge/` package with an explicit module boundary for source storage, preparation, search, and provenance.
- [X] T002 [P] Create the feature test module at `evals/deterministic/test_knowledge_sources.py` with fixtures for temporary homes, authenticated users, and seeded source content.
- [X] T003 [P] Add the knowledge feature routes and navigation labels to the dashboard route inventory in `tini/ops/dashboard.py` and `tini/ops/static/js/main.js` without enabling unimplemented actions.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Build the shared persistence, storage boundary, permissions, and failure-handling primitives required by every user story.

**Checkpoint**: Foundation ready; user-story work can proceed independently.

- [X] T004 Add additive SQLite schema and migration handling for knowledge sources, source versions, passages, preparation runs, groups, and citation snapshots in `tini/db.py`.
- [X] T005 [P] Define the replaceable knowledge-store protocol and local SQLite implementation boundary in `tini/memory/knowledge/store.py`.
- [X] T006 [P] Implement source status constants, validation errors, and transition rules in `tini/memory/knowledge/models.py`.
- [X] T007 [P] Add source retrieval permission checks using existing `memory.read` and `memory.write` permissions in `tini/ops/auth.py` and `tini/ops/dashboard.py`.
- [X] T008 Add bounded passage normalization and FTS-safe query helpers in `tini/memory/knowledge/search.py`, reusing the existing Unicode query behavior from `tini/memory/semantic/store.py`.
- [X] T009 Add foundational schema, migration, protocol, validation, and permission regression tests in `evals/deterministic/test_knowledge_sources.py`.

---

## Phase 3: User Story 1 - Add and Organize Knowledge Sources (Priority: P1) MVP

**Goal**: Authorized users can create, inspect, edit, and group knowledge sources with validated metadata.

**Independent Test**: Create a source with title and content, confirm it appears in the source list with metadata, edit its group, and reopen it without losing content.

### Tests for User Story 1

- [X] T010 [P] [US1] Add source creation, required-field validation, source listing, source detail, editing, and grouping tests in `evals/deterministic/test_knowledge_sources.py`.

### Implementation for User Story 1

- [X] T011 [P] [US1] Implement Knowledge Source and Knowledge Group CRUD operations in `tini/memory/knowledge/store.py` using the foundational storage boundary.
- [X] T012 [US1] Implement validated source and group dashboard endpoints from `contracts/knowledge-source-dashboard.md` in `tini/ops/dashboard.py`.
- [X] T013 [US1] Render the Knowledge area source list, group controls, create form, edit form, loading state, empty state, and validation errors in `tini/ops/static/js/views.js`.
- [X] T014 [US1] Wire Knowledge navigation, page titles, and source-detail routing in `tini/ops/static/js/main.js` and `tini/ops/static/index.html`.

**Checkpoint**: User Story 1 is independently usable: a user can create and organize sources even before preparation and agent retrieval are enabled.

---

## Phase 4: User Story 2 - Prepare and Maintain Source Knowledge (Priority: P1)

**Goal**: Sources become searchable through an explicit, retryable lifecycle and can be refreshed or disabled safely.

**Independent Test**: Create a source, verify it reaches ready, force a preparation failure and retry it, disable it, and verify its status prevents retrieval without deleting the source.

### Tests for User Story 2

- [ ] T015 [P] [US2] Add preparation success, failed preparation, retry idempotency, refresh versioning, enable/disable transitions, duplicate-content detection, and failure-isolation tests in `evals/deterministic/test_knowledge_sources.py`.

### Implementation for User Story 2

- [X] T016 [P] [US2] Implement immutable source versions, passage creation, content fingerprints, and preparation-run records in `tini/memory/knowledge/preparation.py`.
- [X] T017 [US2] Implement retryable source preparation and lifecycle actions in `tini/memory/knowledge/service.py` with explicit `PENDING`, `READY`, `FAILED`, `DISABLED`, and `REMOVED` transitions.
- [X] T018 [US2] Add source refresh and lifecycle action endpoints with idempotent failure handling in `tini/ops/dashboard.py`.
- [X] T019 [US2] Render preparation status, retry, refresh, enable, disable, remove, and failure-reason controls in `tini/ops/static/js/views.js`.
- [ ] T020 [US2] Add source-version and preparation-history detail rendering in `tini/ops/static/js/views.js` without exposing disabled or failed passages as ready results.

**Checkpoint**: User Stories 1 and 2 work independently; users can maintain a trustworthy source inventory before connecting it to chat retrieval.

---

## Phase 5: User Story 3 - Use Knowledge in Agent Answers (Priority: P1)

**Goal**: The agent retrieves relevant ready source passages through the existing gate and records verifiable citations.

**Independent Test**: Seed a ready source with a distinctive fact, ask a related question, verify the answer includes the fact and citation, then disable the source and verify it is no longer retrieved.

### Tests for User Story 3

- [ ] T021 [P] [US3] Add retrieval selection, disabled-source exclusion, no-supported-source behavior, source-version consistency, citation persistence, and historical-citation readability tests in `evals/deterministic/test_knowledge_sources.py`.

### Implementation for User Story 3

- [X] T022 [US3] Implement ready-source retrieval with bounded top-k passages and provenance-rich result objects in `tini/memory/knowledge/search.py`.
- [X] T023 [US3] Integrate knowledge retrieval after the existing retrieval gate alongside facts and episodes in `tini/memory/__init__.py`.
- [X] T024 [US3] Extend answer metadata persistence to store source-version and passage citations without changing existing chat-history behavior in `tini/runtime/session.py` and `tini/db.py`.
- [ ] T025 [US3] Update the dashboard chat response rendering to distinguish source-backed claims and show clickable citation details in `tini/ops/static/js/dock.js` and `tini/ops/static/js/views.js`.
- [X] T026 [US3] Ensure retrieval and citation failures fail soft, preserve the normal agent answer path, and emit traceable status details in `tini/memory/knowledge/service.py` and `tini/app.py`.

**Checkpoint**: The app can answer from user-managed knowledge while preserving the existing loop, retrieval gate, memory stores, and historical provenance.

---

## Phase 6: User Story 4 - Search and Review Knowledge (Priority: P2)

**Goal**: Users can search source passages directly, inspect context, and review source history to correct the app's knowledge.

**Independent Test**: Search for a distinctive phrase, open a result, inspect its source and passage context, and verify that no-match results provide a useful empty state.

### Tests for User Story 4

- [ ] T027 [P] [US4] Add direct search, result context, source detail, no-match, status filtering, pagination, and permission tests in `evals/deterministic/test_knowledge_sources.py`.

### Implementation for User Story 4

- [ ] T028 [US4] Implement direct knowledge search and paginated source/detail queries in `tini/memory/knowledge/search.py` and `tini/memory/knowledge/store.py`.
- [ ] T029 [US4] Expose search, source detail, version history, and preparation history responses through `tini/ops/dashboard.py` according to the dashboard contract.
- [ ] T030 [US4] Render search input, result passages, source links, no-match state, pagination, and history panels in `tini/ops/static/js/views.js`.
- [ ] T031 [US4] Add source provenance links from chat citations back to the Knowledge detail view in `tini/ops/static/js/dock.js` and `tini/ops/static/js/main.js`.

**Checkpoint**: All four original user stories are independently testable and the user can inspect what the app knows and why.

## Phase 7: User Story 5 - Import and Refresh Google Drive Documents (Priority: P1)

**Goal**: Authorized users can import a connected, read-only Google Drive document by File ID and keep one Knowledge document synchronized across Drive revisions.

**Independent Test**: Submit a Drive File ID with a group and expiry date, verify the imported document, sync the unchanged file to confirm idempotency, then change the Drive revision and sync again to confirm a new version on the same source.

### Tests for User Story 5

- [ ] T032 [P] [US5] Add Google Drive import, permission, validation, unchanged-revision idempotency, changed-revision versioning, expiry, and historical-provenance tests in `evals/deterministic/test_knowledge_sources.py`.

### Implementation for User Story 5

- [X] T033 [US5] Add the Knowledge-area Import from Google Drive form with File ID, visible-group selector, expiry date, loading, success, and human-readable error states in `tini/ops/static/js/views.js`.
- [X] T034 [US5] Wire the Drive import action into Knowledge navigation/detail rendering and refresh the source list after a successful sync in `tini/ops/static/js/main.js` and `tini/ops/static/js/views.js`.
- [X] T035 [US5] Document the File ID extraction flow, read-only OAuth prerequisite, sync behavior, and versioning validation in `specs/012-knowledge-source-brain/quickstart.md`.

**Checkpoint**: A connected user can import and refresh Drive documents from Knowledge without a Drive Picker or duplicate sources.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Validate performance, security, documentation, and release readiness across all stories.

- [ ] T036 [P] Add indexes and bounded-query benchmarks for source status, current version, passage lookup, and citation lookup in `tini/db.py` and `evals/deterministic/test_knowledge_sources.py`.
- [ ] T037 [P] Add HTML escaping and permission regression coverage for source titles, origins, content excerpts, errors, and citation text in `evals/deterministic/test_knowledge_sources.py`.
- [X] T038 [P] Document the v1 SQLite storage decision, replaceable storage boundary, source lifecycle, and future backend extension point in `specs/012-knowledge-source-brain/research.md` and `specs/012-knowledge-source-brain/quickstart.md`.
- [ ] T039 Run the complete quickstart validation flow and deterministic release gate from `specs/012-knowledge-source-brain/quickstart.md` and `Makefile`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies; creates the package and test surface.
- **Foundational (Phase 2)**: Depends on Setup; blocks all user-story implementation.
- **User Story 1 (Phase 3)**: Depends on Foundational; establishes source and group CRUD.
- **User Story 2 (Phase 4)**: Depends on Foundational and the source entities from US1; can begin after T011, but its tests and preparation logic should remain independently runnable.
- **User Story 3 (Phase 5)**: Depends on Foundational and the ready-source lifecycle from US2.
- **User Story 4 (Phase 6)**: Depends on Foundational and searchable passages from US2; citation deep links from US3 are integrated when available.
- **User Story 5 (Phase 7)**: Depends on the existing Google Drive OAuth connector, US1 source/group records, and US2 version/preparation lifecycle.
- **Polish (Phase 8)**: Depends on all desired user stories.

### User Story Dependencies

- **US1 (P1)**: Foundational only; MVP starting point.
- **US2 (P1)**: Requires US1 source records, but preparation can be developed in parallel with US1 after the schema boundary is complete.
- **US3 (P1)**: Requires US2's `READY` source lifecycle and passage records.
- **US4 (P2)**: Requires US2's passage search; citation deep-link integration optionally follows US3.
- **US5 (P1)**: Requires the existing Google Drive OAuth connector, US1 source/group records, and US2 version/preparation lifecycle; it can proceed independently of direct search UI.

### Parallel Opportunities

- T002, T003 can run in parallel after task setup.
- T005, T006, T007, and T008 can run in parallel after schema decisions are agreed.
- T010/T011, T015/T016, T021/T022, and T027/T028 are test/service pairs that can be prepared in parallel only when the shared contracts are stable; tests must fail before implementation is accepted.
- Within each story, dashboard backend work and static UI work can proceed in parallel after their service contract is fixed.
- T036, T037, and T038 can run in parallel after the stories stabilize.
- T032/T033 can run in parallel after the existing Drive sync contract is confirmed; T035 follows the UI and test behavior.

## Parallel Example: User Story 1

```text
Task: T010 [US1] Add source CRUD and grouping regression tests in evals/deterministic/test_knowledge_sources.py
Task: T011 [P] [US1] Implement source and group CRUD in tini/memory/knowledge/store.py
Task: T012 [US1] Implement source CRUD dashboard endpoints in tini/ops/dashboard.py
Task: T013 [P] [US1] Render the source list and forms in tini/ops/static/js/views.js
```

## Parallel Example: User Story 2

```text
Task: T015 [US2] Add lifecycle and failure-isolation tests in evals/deterministic/test_knowledge_sources.py
Task: T016 [P] [US2] Implement immutable versions and preparation records in tini/memory/knowledge/preparation.py
Task: T019 [P] [US2] Render lifecycle status and retry controls in tini/ops/static/js/views.js
```

## Parallel Example: User Story 5

```text
Task: T032 [P] [US5] Add Google Drive sync regression tests in evals/deterministic/test_knowledge_sources.py
Task: T033 [US5] Add the Drive import form in tini/ops/static/js/views.js
```

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 Setup.
2. Complete Phase 2 Foundational storage, validation, and permission work.
3. Complete Phase 3 User Story 1.
4. Run the US1-focused deterministic tests and demonstrate source creation and grouping.
5. Stop for review before adding preparation and retrieval behavior.

### Incremental Delivery

1. Setup + Foundational: establish the replaceable storage boundary.
2. US1: create and organize sources; demo the knowledge inventory.
3. US2: prepare, refresh, retry, enable, disable, and remove sources; demo lifecycle safety.
4. US3: retrieve source passages in chat with citations; demo the brain answering from a known source.
5. US5: import and refresh Google Drive documents by File ID; demo idempotent versioning.
6. US4: search and inspect knowledge directly; demo transparency and correction.
7. Polish: benchmark, harden permissions and escaping, run the full gate.

## Notes

- Every implementation task includes an exact repository path.
- `[P]` marks tasks that can be worked on independently once their stated prerequisites are satisfied.
- Tests are deterministic and live under `evals/deterministic/`; they do not require an LLM judge.
- No task introduces a new default dependency or changes the existing loop contract.
