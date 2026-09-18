# Implementation Plan: CRM Lead Google Drive Export

**Feature**: Extend `#crm/leads` export with a Google Drive destination.
**Spec**: [spec.md](spec.md)

## Summary

Keep the existing browser CSV export and add a separate Drive export action. The browser sends the currently filtered lead rows to a permission-checked dashboard endpoint. The backend generates UTF-8 CSV with a `.csv` extension that opens in Excel/Google Sheets, uploads it using the optional Google Drive integration, and returns a Drive web link. The UI opens the link only after a successful upload.

## Technical Decisions

- Reuse the existing `googleapiclient` optional dependency and credential cache.
- Add a write-capable Drive scope for export. Existing read-only tokens must produce a clear reauthorization error rather than silently failing.
- Upload CSV UTF-8 with BOM as the Excel-compatible format; do not add `openpyxl` to default dependencies.
- Keep local browser export available when Drive is disconnected or upload fails.
- Upload files with `supportsAllDrives` only if required by the API call; do not add sharing/public permissions automatically.
- Use the current authenticated dashboard session and existing lead visibility rules.

## Code Surfaces

- `tini/memory/knowledge/google_drive.py`: scope handling, upload helper, and Drive link response.
- `tini/ops/dashboard.py`: POST `/api/crm/leads/export/drive`, validation, CSV generation, and error mapping.
- `tini/ops/static/js/views.js`: export action and success/error behavior.
- `evals/deterministic/test_knowledge_sources.py` or a focused CRM deterministic test module: CSV escaping, route contract, and UI assertions.
- `specs/011-crm-lead-management/quickstart.md`: consent and manual validation.

## Validation

- Focused deterministic tests for CSV escaping, empty lead lists, OAuth write-scope errors, and returned web links.
- `node --check tini/ops/static/js/views.js`.
- Existing CRM and dashboard route tests.
- Manual flow: connect/re-authorize Drive, apply filters, export, open returned link, and verify Vietnamese text and eight columns.
