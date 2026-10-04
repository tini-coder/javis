# Quickstart: CRM Gmail Inbox

## Prerequisites

- Project environment synced with `uv sync --extra gcal`.
- Gmail API enabled in Google Cloud.
- OAuth Client ID downloaded as a Desktop app JSON.
- Credentials saved as `.tini/credentials.json` or configured through `GOOGLE_GMAIL_CREDENTIALS_FILE`.

## Validate without a real Gmail account

```bash
uv run pytest -q evals/deterministic/test_gmail_inbox.py
node --check tini/ops/static/js/main.js
node --check tini/ops/static/js/views.js
```

Expected result: all focused tests pass; JavaScript syntax checks exit successfully.

## Manual flow

1. Start the dashboard with `uv run python -m tini.ops.dashboard`.
2. Open `http://localhost:9000` and go to CRM → Gmail Inbox.
3. With no token, verify the page shows a connect state and makes no messages request.
4. Open Settings → Connections → Gmail and choose Connect Gmail.
5. Complete Google consent in the browser window.
6. Return to Inbox and verify real Gmail message IDs and metadata appear.
7. Search, change labels, and load more; verify cursors reset when the query changes.
8. Disconnect and verify the page returns to the connected-required state.
