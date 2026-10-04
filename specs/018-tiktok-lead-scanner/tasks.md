# Tasks: TikTok Lead Scanner

**Prerequisites**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [quickstart.md](quickstart.md)

## Phase 1: Foundation

- [x] T001 [P] Add fixture HTML/results and TikTok scanner contract tests in `tests/test_social_leads.py`.
- [x] T002 [P] Add a focused TikTok source/result fixture helper in `tests/fixtures/tiktok.py`.

## Phase 2: User Story 1 - Scan TikTok Sources

- [x] T003 [US1] Replace sample leads with bounded public-source extraction and keyword filtering in `tini/services/scanners/tiktok.py`.
- [x] T004 [US1] Normalize public TikTok results into stable `RawLead` records with source metadata in `tini/services/scanners/tiktok.py`.
- [x] T005 [US1] Report blocked source, login wall, unavailable metadata, and per-source failures without synthetic fallback leads in `tini/services/scanners/tiktok.py`.

## Phase 3: User Story 2 - Score and Persist TikTok Leads

- [x] T006 [US2] Add worker integration tests for TikTok scoring, contact extraction, persistence, limit handling, and deduplication in `tests/test_social_leads.py`.
- [ ] T007 [US2] Adjust TikTok worker error/result reporting only where required to preserve explicit partial/failure status in `tini/services/scanners/worker.py`.

## Phase 4: User Story 3 - Configure and Review TikTok Scans

- [ ] T008 [US3] Verify TikTok configuration and lead-list behavior through deterministic dashboard/CRM contract coverage in `tests/test_social_leads.py`.
- [ ] T009 [US3] Add a clear TikTok public-source limitation or failure message to the existing scan UI if the worker exposes a user-facing error in `tini/ops/static/js/views.js`.

## Phase 5: Polish and Release Validation

- [ ] T010 Run focused social-lead tests, JavaScript syntax checks for changed assets, and `make gate`.
- [ ] T011 Review the TikTok adapter for fabricated fallback data, credential handling, unbounded crawling, and unrelated changes.

## Dependencies

- T001-T002 establish the deterministic fixture boundary.
- US1 depends on the fixture boundary and blocks real ingestion validation.
- US2 depends on normalized `RawLead` output and reuses the existing worker.
- US3 depends on the existing channel configuration and persisted lead contract.
- T010-T011 follow implementation.

## Parallel Opportunities

- T001 and T002 can run in parallel.
- T006 and T008 can run in parallel after T003-T005.

## MVP Scope

T001-T007: replace TikTok sample data with bounded public-source extraction and
prove it flows through the existing scoring, persistence, and deduplication
pipeline.