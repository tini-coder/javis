# Tasks: Knowledge Group Access

## Phase 1: Setup

**Wave 1 — independent:**

- [x] **T001** [P] Define migration and normalized role-group grant schema with compatibility seeding for existing roles · `tini/db.py`
- [x] **T002** [P] Add group access permission vocabulary and role grant helpers · `tini/ops/auth.py`

## Phase 2: Foundational Access Boundary

**Wave 2 — independent after Wave 1:**

- [x] **T003** Implement visible-group resolution and role-aware source/group queries · `tini/memory/knowledge/store.py`
- [x] **T004** Add role-aware search filtering for ready passages and retrieval callers · `tini/memory/knowledge/search.py`, `tini/memory/__init__.py`

**⟶ Wait for Wave 2 to finish, then:**

- [x] **T005** Apply the shared visibility boundary to knowledge GET/POST routes, group CRUD, source details, mutations, and search · `tini/ops/dashboard.py`

## Phase 3: User Story 1 — Manage Knowledge Groups

### Tests

- [x] **T006** [P] Add group CRUD, deletion ungrouping, authorization, and migration tests · `evals/deterministic/test_knowledge_sources.py`

### Implementation

**Wave 3 — independent after Wave 2:**

- [x] **T007** Add administrator group management view, create/edit/delete controls, and source counts · `tini/ops/static/js/views.js`
- [x] **T008** Add group management navigation/role visibility and responsive styles · `tini/ops/static/js/auth.js`, `tini/ops/static/style.css`

**Checkpoint**: An administrator can manage groups without deleting or corrupting sources.

## Phase 4: User Story 2 — Configure Role Group Visibility

### Tests

- [x] **T009** [P] Add role grant persistence, admin bypass, allow/deny list, detail, search, and retrieval tests · `evals/deterministic/test_knowledge_sources.py`

### Implementation

**Wave 4 — after group management contract is stable:**

- [x] **T010** Extend role API payloads with group grants and persist them transactionally · `tini/ops/auth.py`, `tini/ops/dashboard.py`
- [x] **T011** Add per-role group grant checkboxes and load/save behavior to role administration · `tini/ops/static/js/auth.js`

**Checkpoint**: Each role can be granted or denied each knowledge group and enforcement is server-side.

## Phase 5: User Story 3 — Preserve Source Workflows

**Wave 5 — after access enforcement:**

- [x] **T012** Filter existing table/map knowledge UI data and group selectors to the signed-in user's visible groups while retaining allowed source actions · `tini/ops/static/js/views.js`
- [x] **T013** Verify historical citations, ungrouped sources, and source lifecycle actions remain safe under group restrictions · `tini/memory/knowledge/store.py`, `tini/ops/dashboard.py`

## Phase 6: Polish

- [x] **T014** Run knowledge deterministic tests, JavaScript syntax checks, and the relevant lint/diagnostic gates against the Success Criteria · repository validation

## Phase 7: Follow-up UX

- [x] **T015** Add a `Manage Group` button beside `Add source` and move group CRUD into an administrator popup with per-group document counts · `tini/ops/static/js/views.js`, `tini/ops/static/style.css`
- [x] **T016** Enforce non-empty group deletion rejection in the store/API and add regression coverage · `tini/memory/knowledge/store.py`, `tini/ops/dashboard.py`, `evals/deterministic/test_knowledge_sources.py`
- [x] **T017** Validate popup group management, deletion guard, JavaScript syntax, and focused deterministic tests · repository validation

## Phase 8: Document Validity and Version Lifecycle

- [x] **T018** Add source expiration and pending-version schema migration with backward-compatible defaults · `tini/db.py`
- [x] **T019** Keep the active version live while preparing a new pending version, promoting only on success · `tini/memory/knowledge/store.py`, `tini/memory/knowledge/preparation.py`
- [x] **T020** Exclude expired sources from search/retrieval and expose version/expiry metadata through source APIs · `tini/memory/knowledge/search.py`, `tini/ops/dashboard.py`
- [x] **T021** Add expiration input, active/pending version display, and preparation history controls to the Knowledge UI · `tini/ops/static/js/views.js`, `tini/ops/static/style.css`
- [x] **T022** Add deterministic tests for expiration, successful promotion, failed preparation fallback, and citation-safe history · `evals/deterministic/test_knowledge_sources.py`
- [x] **T023** Run focused knowledge/auth/dashboard tests plus Python and JavaScript validation · repository validation

## Phase 9: Source Detail Editing

- [x] **T024** Replace source alert detail with an editable source modal showing versions, expiry, and preparation history · `tini/ops/static/js/views.js`, `tini/ops/static/style.css`
- [x] **T025** Support JSON metadata/content edits through the source endpoint and preserve remove lifecycle behavior · `tini/ops/dashboard.py`
- [x] **T026** Add source modal edit/remove contract coverage and run focused validation · `evals/deterministic/test_knowledge_sources.py`, repository validation

## Phase 10: Default Knowledge Map

- [x] **T027** Make Map the default document list view and preserve Table as an explicit alternate · `tini/ops/static/js/views.js`
- [x] **T028** Verify group/expiry editing from the source detail popup and default Map behavior · `evals/deterministic/test_knowledge_sources.py`, repository validation

## Phase 11: Google Drive Connector

- [x] **T029** Add Drive source metadata and backward-compatible schema migration · `tini/db.py`, `tini/memory/knowledge/store.py`
- [x] **T030** Add read-only Drive OAuth, file export/download, idempotent revision sync, and lifecycle promotion · `tini/memory/knowledge/google_drive.py`, `tini/memory/knowledge/preparation.py`
- [x] **T031** Add deterministic connector revision and group-preservation coverage · `evals/deterministic/test_knowledge_sources.py`
- [x] **T033** Expose authenticated Drive sync by file ID through the dashboard API · `tini/ops/dashboard.py`
- [x] **T034** Register Google Drive in the Connections surface with enable toggle, OAuth client path, health probe, and logo · `tini/integrations.py`, `tini/memory/knowledge/google_drive.py`, `tini/ops/static/logos/connections/google_drive.svg`
- [ ] **T032** Add dashboard Drive picker/sync controls and scheduled sync worker · `tini/ops/static/js/views.js`, `tini/ops/dashboard.py`, `tini/ops/knowledge_sync.py`

Connector status: the backend, file-based credential import, authenticated file-ID sync API, Connections card, idempotent revision sync, and lifecycle promotion are implemented. Drive Picker and scheduled background sync remain deferred.

## Dependencies & Execution Order

Schema and auth helpers (Wave 1) block visibility queries (Wave 2), which block dashboard enforcement and UI work. Group CRUD and role grant UI follow the server contracts. Validation runs after all implementation waves.
