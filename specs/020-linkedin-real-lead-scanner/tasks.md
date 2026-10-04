# Tasks: LinkedIn Real Lead Scanner

## Phase 1: Setup

**Wave 1 - independent:**

- [ ] **T001** [P] [US1] Add LinkedIn fixture payloads and source-faithfulness test helpers without network access · `tests/fixtures/`, `tests/test_social_leads.py`
- [ ] **T002** [P] [US2] Define deterministic assertions for verified, empty, skipped, partial, and failed scan outcomes · `tests/test_social_leads.py`

## Phase 2: Foundational

**Wave 1 - independent:**

- [ ] **T003** [P] [US1] Extend the scanner boundary only where needed to carry source evidence and explicit missing-field semantics · `tini/services/scanners/base.py`
- [ ] **T004** [P] [US3] Add live-versus-demo provenance rules to the social lead data model/migration without deleting existing local data · `tini/db.py`

**-> Wait for Wave 1 to finish, then:**

- [ ] **T005** [US1] Make worker channel resolution explicit and fail closed for an unavailable or unregistered LinkedIn adapter · `tini/services/scanners/worker.py`

## Phase 3: User Story 1 - Scan Authorized LinkedIn Sources

### Tests

- [ ] **T006** [US1] Add failing fixture tests for LinkedIn URL validation, source extraction, keyword matching, stable identity, missing fields, and result limits · `tests/test_social_leads.py`

### Implementation

**Wave 1 - scanner adapter:**

- [ ] **T007** [US1] Implement a bounded LinkedIn scanner that accepts only allowed LinkedIn sources and never emits synthetic fallback results · `tini/services/scanners/linkedin.py`
- [ ] **T008** [US1] Normalize observed LinkedIn fields and provenance into `RawLead` while preserving empty source fields as empty · `tini/services/scanners/linkedin.py`

**-> Wait for Wave 1 to finish, then:**

- [ ] **T009** [US1] Register the LinkedIn adapter and verify the worker passes configured keywords, sources, and limits unchanged · `tini/services/scanners/worker.py`

### Checkpoint

A fixture-backed LinkedIn scan returns only source-faithful, bounded results and never produces another platform's records.

## Phase 4: User Story 2 - See Evidence and Honest Failure States

### Tests

- [ ] **T010** [US2] Add tests proving blocked, unauthorized, CAPTCHA, malformed, unavailable, empty, missing-ID, and partial sources create no fabricated leads · `tests/test_social_leads.py`
- [ ] **T011** [US2] Add job/API contract tests for explicit empty, skipped, partial, and failed outcomes · `evals/deterministic/test_dashboard_routes.py`, `tests/test_social_leads.py`

### Implementation

**Wave 1 - job and persistence outcome:**

- [ ] **T012** [US2] Preserve source-level errors and verified counts in scan job results without reporting fabricated success · `tini/services/scanners/worker.py`, `tini/ops/social_leads.py`
- [ ] **T013** [US2] Separate seeded/demo LinkedIn records from live scan output and counts · `tini/db.py`, `tini/ops/dashboard.py`

**-> Wait for Wave 1 to finish, then:**

- [ ] **T014** [US2] Render LinkedIn source evidence and honest scan failure/partial messages in the existing scan UI · `tini/ops/static/js/views.js`

### Checkpoint

Operators can inspect source evidence and can tell empty, blocked, partial, and failed scans apart from live lead rows.

## Phase 5: User Story 3 - Persist and Deduplicate Verified Leads

### Tests

- [ ] **T015** [US3] Add worker tests for persistence, stable-ID deduplication, provenance retention, and enrichment not overwriting observed fields · `tests/test_social_leads.py`

### Implementation

**Wave 1 - persistence integration:**

- [ ] **T016** [US3] Integrate verified LinkedIn results with existing scoring/contact extraction while keeping observed fields authoritative · `tini/services/scanners/worker.py`
- [ ] **T017** [US3] Ensure CRM queries and channel filters distinguish live verified LinkedIn leads from demo records · `tini/ops/social_leads.py`

### Checkpoint

Repeated fixture scans do not duplicate leads, and CRM rows retain the source evidence that justified their existence.

## Phase 6: Polish

- [ ] **T018** [US1] Run focused scanner/worker/dashboard tests, Python syntax checks, and the deterministic release gate against the spec success criteria · `tests/test_social_leads.py`, `evals/deterministic/test_dashboard_routes.py`, `Makefile`
- [ ] **T019** [US2] Document authorized-source setup, evidence fields, failure meanings, and the no-fabrication guarantee · `specs/020-linkedin-real-lead-scanner/quickstart.md`

## Dependencies & Execution Order

Setup -> Foundational -> User Story 1 -> User Story 2 -> User Story 3 -> Polish. T003/T004 establish the data contract; T005 blocks adapter registration; T007/T008 block worker wiring; failure-state work follows the real adapter; persistence integration follows verified result handling; T018/T019 are final validation and documentation.
