# Tasks: Threads Real Lead Scanner

**Input**: Design documents from `/specs/029-threads-real-lead-scanner/`

## Phase 1: Setup

- [x] T001 Confirm current Threads scan UI, scanner registry, worker persistence, and existing social-lead test helpers in `tini/ops/static/js/views.js`, `tini/services/scanners/worker.py`, `tini/services/scanners/threads.py`, and `tests/test_social_leads.py`
- [x] T002 [P] Add deterministic observed Threads payloads and provider fixtures in `tests/fixtures/threads.py`

## Phase 2: Foundational

- [x] T003 [P] Define the injectable Threads provider/normalization boundary and validation errors in `tini/services/scanners/threads.py`
- [x] T004 [P] Add scanner contract and failure-state assertions in `tests/test_threads_scanner.py`
- [x] T005 Confirm worker status semantics preserve completed-empty versus partial/failed access in `tini/services/scanners/worker.py` and `tests/test_social_leads.py`

## Phase 3: User Story 1 - Scan Authorized Threads Sources (Priority: P1)

**Goal**: Replace synthetic generation with bounded, keyword-filtered, source-observed Threads records.

**Independent Test**: Inject a fixture provider and verify valid records preserve observed identity/content/source fields, apply keyword matching, respect the limit, and deduplicate repeated identities.

- [x] T006 [US1] Remove sample author/contact/template generation from `tini/services/scanners/threads.py`
- [x] T007 [US1] Implement source-record normalization and observed-text keyword filtering in `tini/services/scanners/threads.py`
- [x] T008 [US1] Enforce real source identity, source-reference, result-limit, timeout, and bounded retry rules in `tini/services/scanners/threads.py`
- [x] T009 [US1] Add valid, empty, malformed, duplicate, multi-keyword, missing-identity, and limit regression tests in `tests/test_threads_scanner.py`

## Phase 4: User Story 2 - Preserve Source Evidence and Separate Enrichment (Priority: P1)

**Goal**: Persist only verified Threads source facts and keep AI enrichment distinct.

**Independent Test**: Run a fixture scan through the worker and verify one CRM record retains provenance, source verification, source metadata, and enrichment separation.

- [x] T010 [US2] Integrate validated Threads metadata with the existing worker persistence path in `tini/services/scanners/worker.py`
- [x] T011 [US2] Add worker persistence, deduplication, provenance, and enrichment regression tests in `tests/test_social_leads.py`
- [ ] T012 [US2] Add CRM/UI contract assertions for Threads source links, channel labeling, and honest enrichment display in `tests/test_social_leads.py` and `evals/deterministic/test_social_leads.py`

## Phase 5: User Story 3 - Report Access and Data-Quality Failures Honestly (Priority: P1)

**Goal**: Fail closed and expose actionable failure/partial states without fabricated leads.

**Independent Test**: Inject connector unavailable, login/CAPTCHA, timeout, rate-limit, malformed, and partial provider outcomes and verify job status/error behavior with zero fabricated persistence.

- [x] T013 [US3] Normalize provider/access exceptions into explicit Threads scanner diagnostics in `tini/services/scanners/threads.py`
- [x] T014 [US3] Preserve validation skips and source-level failures in scan-job status/error fields in `tini/services/scanners/worker.py`
- [x] T015 [US3] Add failure, partial-success, no-fallback, and zero-fabrication tests in `tests/test_threads_scanner.py` and `tests/test_social_leads.py`
- [x] T016 [US3] Update `#crm/scan` status copy and configuration behavior to distinguish unavailable, empty, partial, and failed Threads scans in `tini/ops/static/js/views.js`
- [ ] T017 [US3] Add dashboard contract assertions for Threads failure states and no synthetic fallback in `evals/deterministic/test_social_leads.py`

## Phase 6: User Story 4 - Review Verified Threads Leads in CRM (Priority: P2)

**Goal**: Make verified Threads provenance visible in the existing CRM workflow.

**Independent Test**: Open a fixture-backed Threads lead in CRM and verify channel, source reference, observed text/time, and enrichment distinction.

- [x] T018 [US4] Ensure Threads source metadata and original source links render in the existing CRM detail view in `tini/ops/static/js/views.js`
- [ ] T019 [US4] Add CRM detail/source-link regression assertions in `tests/test_social_leads.py`

## Phase 7: Polish & Cross-Cutting Concerns

- [ ] T020 [P] Update Threads scanner documentation and operator limitations in `specs/029-threads-real-lead-scanner/quickstart.md` and `specs/029-threads-real-lead-scanner/contracts/threads-scanner.md`
- [x] T021 Run focused tests for `tests/test_threads_scanner.py`, `tests/test_social_leads.py`, and `tests/test_linkedin_connector.py`; run syntax checks for `tini/services/scanners/threads.py` and `tini/ops/static/js/views.js`
- [ ] T022 Run `make gate` from the repository root using `Makefile` before shipping

## Dependencies & Execution Order

- Phase 1 precedes all implementation work.
- Phase 2 blocks all user stories because the provider contract and job-state semantics are shared.
- User Story 1 establishes valid source records and can begin after Phase 2.
- User Story 2 depends on User Story 1's normalized record contract.
- User Story 3 depends on User Story 1 and shares worker semantics with User Story 2.
- User Story 4 depends on User Story 2's persisted provenance.
- Polish follows the selected user stories.

## Parallel Opportunities

- T002 and T003 can proceed in parallel after T001.
- T004 can proceed in parallel with T003 by encoding the intended contract.
- T009 can proceed in parallel with T006/T007 once fixture shapes are agreed.
- T011 and T012 can proceed in parallel after T010's field contract is fixed.
- T015 and T016 can proceed in parallel after T013/T014 behavior is defined.

## MVP Scope

Implement User Stories 1 through 3 first: real observed Threads records, provenance-safe worker persistence, and honest failure states. User Story 4 is required before broad CRM use but can follow the core accuracy gate.
