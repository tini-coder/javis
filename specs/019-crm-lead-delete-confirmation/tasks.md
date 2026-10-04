# Tasks: CRM Lead Hard Delete Confirmation

## Phase 1: Foundational

**Wave 1 - independent:**

- [x] **T001** [P] [US1] Add a service helper that permanently deletes exactly one `social_leads` row by ID and reports whether a row was removed · `tini/ops/social_leads.py`
- [x] **T002** [P] [US1] Add focused tests for deleting an existing lead, preserving unrelated leads, and handling a missing ID · `tests/test_crm_leads.py`

**-> Wait for Wave 1 to finish, then:**

- [x] **T003** [US1] Add the authenticated dashboard delete route and JSON success/not-found/error responses · `tini/ops/dashboard.py`

## Phase 2: User Story 1 - Confirm and Permanently Delete a Lead

### Tests

- [x] **T004** [US1] Add UI contract assertions for the trash action, warning popup, cancel path, OK request, and refresh/error handling · `tests/test_crm_leads.py`

### Implementation

**Wave 1 - single UI slice:**

- [x] **T005** [US1] Replace the row trash placeholder alert with a lead-specific confirmation popup and cancel/close behavior · `tini/ops/static/js/views.js`
- [x] **T006** [US1] Wire the popup OK action to the hard-delete route, remove only after success, and reload CRM data/KPIs with an error fallback · `tini/ops/static/js/views.js`

### Checkpoint

The user can cancel safely or confirm a permanent delete for any visible lead, with persistence and KPI/list state kept honest.

## Phase 3: Polish

- [x] **T007** [US1] Run focused CRM tests and JavaScript syntax validation against the success criteria · `tests/test_crm_leads.py`, `tini/ops/static/js/views.js`

## Dependencies & Execution Order

T001 and T002 can proceed independently; T003 depends on T001; T004-T006 depend on the backend contract; T007 runs after all implementation tasks.
