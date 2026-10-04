# Quickstart: CRM Lead Google Drive Export

## Prerequisites

- Install the optional Google integration: `uv pip install -e '.[gcal]'`.
- Configure a Google OAuth Desktop client JSON.
- Run `tini connect google-drive` once after this feature is enabled. The consent must include Drive file access; an older read-only token cannot upload exports.
- Start the dashboard with `make dashboard` and sign in with a user that has `memory.read`.

## Manual validation

1. Open `http://localhost:9000/#crm/leads`.
2. Apply search, status, or channel filters.
3. Click `Lưu vào Drive` beside the local `Xuất Excel` action.
4. Confirm a dated `CRM_Leads_Export_*.csv` file is created in Drive and the returned Drive link opens in a new tab.
5. Open the file in Excel or Google Sheets and verify the eight CRM columns, Vietnamese text, commas, quotes, and multiline AI reasons.
6. Use `Xuất Excel` when Drive is disconnected or upload fails; the local export remains available.

## Deterministic validation

```bash
uv run pytest tests/test_crm_leads.py -q
node --check tini/ops/static/js/views.js
```

The Drive API call is not made by deterministic tests. Validate the real upload only with a connected test Drive account.
