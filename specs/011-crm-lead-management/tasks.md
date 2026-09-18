# Tasks: CRM Lead Google Drive Export

**Prerequisite**: [plan.md](plan.md), [spec.md](spec.md)

## Phase 1: OAuth and backend foundation

- [X] T001 Add a Drive export scope constant and credential-scope compatibility handling in `tini/memory/knowledge/google_drive.py`.
- [X] T002 Add a reusable CSV export serializer with UTF-8 BOM, RFC-safe quoting, and the eight CRM columns in `tini/ops/dashboard.py` or `tini/ops/crm_export.py`.
- [X] T003 Add deterministic tests for CSV quoting, Vietnamese text, empty fields, and no-lead exports in `tests/test_crm_leads.py`.

## Phase 2: Drive export endpoint

- [X] T004 Add `POST /api/crm/leads/export/drive` with authenticated-session checks and current filtered lead payload handling in `tini/ops/dashboard.py`.
- [X] T005 Upload the generated CSV to Drive with a dated filename and return the Drive web link without changing file sharing permissions in `tini/memory/knowledge/google_drive.py`.
- [X] T006 Map disconnected, read-only, expired, and upload failures to human-readable JSON errors while preserving the local export path in `tini/ops/dashboard.py`.
- [X] T007 Add endpoint/UI contract tests for the export path in `tests/test_crm_leads.py`.

## Phase 3: CRM UI

- [X] T008 Add a distinct `Export to Google Drive` action beside the existing local CSV export in `tini/ops/static/js/views.js`.
- [X] T009 Post the currently filtered rows, open the returned Drive link only on success, and show a retry/local-download fallback on failure in `tini/ops/static/js/views.js`.
- [X] T010 Add UI contract assertions and run `node --check` for `tini/ops/static/js/views.js` in `tests/test_crm_leads.py`.

## Phase 4: Validation and documentation

- [X] T011 Document Drive reauthorization, export behavior, link handling, and manual verification in `specs/011-crm-lead-management/quickstart.md`.
- [ ] T012 Run focused CRM tests, dashboard tests, and the deterministic release gate from `Makefile`.

## Dependencies

- T001 blocks T005 and requires a deliberate OAuth re-consent path.
- T002/T003 can proceed independently before endpoint wiring.
- T004 depends on T002; T005/T006 depend on T001 and T004.
- T008/T009 depend on the endpoint contract; T010 follows the UI edit.
- T011/T012 follow implementation.
