# Tasks: Facebook Group Comment Scanner Page

## Phase 1: Foundational

**Wave 1 - independent:**

- [x] **T001** [P] [US1] Add Facebook Group fixture pages, session markers, comment records, and no-fabrication test helpers · `tests/fixtures/facebook_group.py`, `tests/test_social_leads.py`
- [ ] **T002** [P] [US2] Define normalized Facebook comment evidence and failure-state assertions · `tests/test_social_leads.py`

**-> Wait for Wave 1 to finish, then:**

- [x] **T003** [US2] Extend Facebook scanner normalization to require real comment/source identity and remove random ID fallback · `tini/services/scanners/facebook.py`
- [x] **T004** [US2] Preserve comment IDs, parent post/group URLs, retrieval metadata, and verified status through worker persistence · `tini/services/scanners/worker.py`, `tini/db.py`

## Phase 2: User Story 1 - Open the Facebook Social Page

### Tests

- [x] **T005** [US1] Add navigation/view contract tests for Facebook under SOCIAL and the dedicated page controls · `tests/test_crm_leads.py`, `tests/test_social_leads.py`

### Implementation

**Wave 1:**

- [x] **T006** [US1] Add the Facebook navigation item directly under the SOCIAL section and register the hash subroute/title · `tini/ops/static/index.html`, `tini/ops/static/js/main.js`
- [x] **T007** [US1] Render the Facebook page with session status, Group URL, keywords, limits, scan action, job state, and comment table · `tini/ops/static/js/views.js`

### Checkpoint

The user can open Facebook under SOCIAL and see honest session/configuration/scan states without fake rows.

## Phase 3: User Story 2 - Scan Authorized Group Comments

### Tests

- [ ] **T008** [US2] Add parser tests for valid comments, nested replies, keyword filtering, real IDs, source URLs, limits, and duplicate comments · `tests/test_social_leads.py`

### Implementation

**Wave 1:**

- [ ] **T009** [US2] Add persistent browser-session ownership and health-check behavior without exposing cookies or credentials · `tini/services/scanners/facebook_session.py`, `tini/ops/dashboard.py`
- [x] **T010** [US2] Implement bounded Playwright Group navigation, comment expansion, extraction, and source validation · `tini/services/scanners/facebook.py`

**-> Wait for Wave 1 to finish, then:**

- [ ] **T011** [US2] Connect the Facebook page scan action to the existing scan-job endpoint and refresh verified comments/results · `tini/ops/dashboard.py`, `tini/ops/static/js/views.js`

### Checkpoint

An authorized Group scan returns only observed, keyword-matching comments with real source evidence.

## Phase 4: User Story 3 - Handle Session and Access Failures

### Tests

- [ ] **T012** [US3] Add deterministic tests for missing/expired session, login wall, CAPTCHA, permission error, unavailable Group, partial source, and missing-ID skips · `tests/test_social_leads.py`

### Implementation

**Wave 1:**

- [ ] **T013** [US3] Map session/access/CAPTCHA/timeout/selector failures to explicit scan-job outcomes and redacted messages · `tini/services/scanners/facebook.py`, `tini/services/scanners/worker.py`
- [ ] **T014** [US3] Render blocked, login-required, partial, empty, and validation-skip states in the Facebook page · `tini/ops/static/js/views.js`

### Checkpoint

Operators can distinguish an empty Group from an inaccessible or failed scan.

## Phase 5: User Story 4 - Review and Promote Verified Comments

### Tests

- [ ] **T015** [US4] Add tests for evidence detail rendering, source links, enrichment separation, and CRM deduplication by real comment ID · `tests/test_social_leads.py`, `tests/test_crm_leads.py`

### Implementation

- [ ] **T016** [US4] Add comment detail/evidence view and verified/enrichment labels to the Facebook page · `tini/ops/static/js/views.js`

### Checkpoint

Sales can review a real comment's origin and CRM enrichment before acting on it.

## Phase 6: Polish

- [ ] **T017** [US1] Document browser login/session setup, Group authorization, limits, failure meanings, and manual verification · `specs/022-facebook-group-comment-inbox/quickstart.md`
- [ ] **T018** [US3] Run focused tests, Python/JavaScript syntax checks, and the deterministic release gate · `tests/test_social_leads.py`, `Makefile`

## Dependencies & Execution Order

Foundational -> User Story 1 -> User Story 2 -> User Story 3 -> User Story 4 -> Polish. T003/T004 establish trustworthy persistence; T006/T007 expose the page; T009/T010 block live Group scanning; T013/T014 depend on scanner failure contracts; T016 depends on verified evidence fields.
