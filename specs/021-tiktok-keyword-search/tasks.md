# Tasks: TikTok Keyword Search Provider

## Phase 1: Foundational

**Wave 1 - independent:**

- [x] **T001** [P] [US1] Add deterministic TikTok Research API response/error fixtures and provider contract tests · `tests/fixtures/tiktok.py`, `tests/test_social_leads.py`
- [x] **T002** [P] [US3] Add configuration fields and redacted setup/error contract for TikTok provider credentials · `tini/config.py`, `.env.example`

**-> Wait for Wave 1 to finish, then:**

- [x] **T003** [US1] Add a stdlib HTTP provider for keyword video query, bearer auth, cursor/search ID pagination, bounded requests, and redacted errors · `tini/services/scanners/tiktok_api.py`
- [x] **T004** [US2] Extend lead provenance persistence for provider, matched keyword, retrieval time, and freshness metadata · `tini/db.py`, `tini/services/scanners/worker.py`

## Phase 2: User Story 1 - Search TikTok by Keyword

### Tests

- [x] **T005** [US1] Add failing scanner tests for keyword-only requests, empty responses, pagination limits, and duplicate video IDs · `tests/test_social_leads.py`

### Implementation

**Wave 1:**

- [x] **T006** [US1] Replace TikTok's no-source empty path with the approved keyword provider and normalize verified video results into `RawLead` · `tini/services/scanners/tiktok.py`
- [x] **T007** [US1] Preserve backward-compatible fixture URL parsing while making keyword-only provider search the product path · `tini/services/scanners/tiktok.py`

### Checkpoint

TikTok scans work from keywords alone when an approved provider is configured and return only bounded, deduplicated video evidence.

## Phase 3: User Story 2 - Preserve Real TikTok Evidence

### Tests

- [x] **T008** [US2] Add tests for stable video ID/URL/content validation and enrichment not overwriting source facts · `tests/test_social_leads.py`

### Implementation

**Wave 1:**

- [x] **T009** [US2] Persist provider/query/retrieval/freshness provenance and expose source verification in CRM results · `tini/services/scanners/worker.py`, `tini/ops/social_leads.py`
- [x] **T010** [US2] Remove the TikTok URL source field and show provider freshness/evidence guidance in configuration and scan results · `tini/ops/static/js/views.js`

### Checkpoint

A keyword-only TikTok lead can be opened and traced to a provider-returned video record.

## Phase 4: User Story 3 - Honest Provider States

### Tests

- [x] **T011** [US3] Add tests for missing credentials, scope errors, expired token, quota, timeout, malformed response, and partial pagination · `tests/test_social_leads.py`, `evals/deterministic/test_dashboard_routes.py`

### Implementation

**Wave 1:**

- [x] **T012** [US3] Map provider setup/auth/quota/outage errors to explicit scan-job outcomes without fallback data · `tini/services/scanners/tiktok_api.py`, `tini/services/scanners/worker.py`
- [x] **T013** [US3] Render actionable setup, freshness, empty, partial, and failed states in the scanner UI · `tini/ops/static/js/views.js`

### Checkpoint

Operators can tell an empty search from an unavailable or unauthorized provider.

## Phase 5: Polish

- [x] **T014** [US1] Document TikTok Research API approval, token setup, archived-data freshness, quota, and migration from URL sources · `specs/021-tiktok-keyword-search/quickstart.md`
- [x] **T015** [US3] Run focused tests, syntax/lint checks, and the deterministic release gate · `tests/test_social_leads.py`, `Makefile`

## Dependencies & Execution Order

Foundational -> User Story 1 -> User Story 2 -> User Story 3 -> Polish. T001/T002 establish fixtures and configuration; T003/T004 block scanner integration; T006/T007 enable keyword-only search; T009/T010 depend on verified provider output; T012/T013 depend on provider error contracts.
