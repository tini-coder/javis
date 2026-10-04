# Implementation Plan: CRM Lead Hard Delete Confirmation

## Summary

Add a protected hard-delete operation for one CRM lead at a time, then connect the existing row trash icon to a reusable confirmation modal. The modal will retain the selected lead ID, cancel without side effects, and refresh the CRM list and KPI data only after a successful delete. Tests will cover the database operation, route contract, and UI behavior.

## Key Decisions

- Reuse the existing CRM modal shell in `tini/ops/static/js/views.js` so the destructive action matches the dashboard.
- Put deletion in `tini/ops/social_leads.py` and expose it through the dashboard's existing authenticated request handling.
- Treat a missing/deleted lead as a failed or no-op delete response rather than reporting success; the UI reloads authoritative data after the request.
- Keep the change focused to the CRM UI, lead service, dashboard route, and CRM tests.

## Files

- `tini/ops/social_leads.py`: add a single-lead hard-delete helper.
- `tini/ops/dashboard.py`: authorize and handle the delete request.
- `tini/ops/static/js/views.js`: replace the placeholder alert with confirmation, request, and refresh behavior.
- `tests/test_crm_leads.py`: add persistence and UI/API contract coverage.
