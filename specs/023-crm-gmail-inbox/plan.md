# Implementation Plan: CRM Gmail Inbox

**Branch**: `feature/crm-gmail-inbox`  
**Date**: 2026-09-17  
**Spec**: [spec.md](spec.md)

## Summary

Add a real Gmail Inbox page under CRM. The page will start with a connection-aware state, trigger the existing Desktop OAuth flow through the dashboard, and fetch Gmail messages through the existing server-side Gmail adapter only after a valid token exists.

## Technical Context

- Dashboard: classic global-scope JavaScript with hash routes in `tini/ops/static/js/main.js` and view renderers in `tini/ops/static/js/views.js`.
- Backend: `ThreadingHTTPServer` routes in `tini/ops/dashboard.py`.
- Gmail adapter: `tini/ops/gmail.py`, using `google-api-python-client` and cached `.tini/gmail-token.json`.
- Connection registry: `tini/integrations.py`; Gmail is opt-in through `TINI_GMAIL`.
- Tests: deterministic pytest cases under `evals/deterministic/`; no live Gmail account required.
- No new dependency: the existing `gcal` extra already supplies the Gmail OAuth/API packages.

## Current Gaps

1. `#crm/gmail` is not present in the title/navigation/view routing.
2. The Gmail OAuth function exists, but there is no dashboard connect/disconnect endpoint or button.
3. The Gmail message APIs exist, but no Inbox UI consumes them.

## Design

1. Add a CRM Gmail nav item and route title.
2. Add an Inbox renderer with connection status, connect action, search/filter controls, paginated table, empty state, and error state.
3. Add server-side OAuth endpoints that call `gmail.connect()` and remove the cached token on disconnect. The browser never receives credentials or token contents.
4. On Inbox load, call status first. Fetch messages only when `connected` is true; pass search, labels, and page tokens to the existing API.
5. Add focused deterministic coverage for OAuth/token lifecycle, message endpoint behavior, pagination/search passthrough, and navigation/view contracts.

## Constitution Check

| Principle | Assessment |
|---|---|
| Clear, readable core | PASS: reuse the existing Gmail adapter and dashboard routing boundaries. |
| No new default dependency | PASS: reuse the existing `gcal` extra. |
| No fabricated data | PASS: render only Gmail API responses and explicit empty states. |
| Deterministic release gate | PASS: mock OAuth and Gmail service calls in fixture tests. |
| Privacy | PASS: OAuth and Gmail API calls remain server-side; tokens stay under `.tini/`. |
| Footprint discipline | PASS: one focused CRM page and two connection endpoints. |

## Project Structure

```text
specs/023-crm-gmail-inbox/
  spec.md
  plan.md
  research.md
  data-model.md
  contracts/gmail-inbox.md
  quickstart.md
  tasks.md

tini/ops/gmail.py
tini/ops/dashboard.py
tini/ops/static/js/main.js
tini/ops/static/js/views.js
evals/deterministic/test_gmail_inbox.py
```

## Validation Strategy

- Run the focused Gmail deterministic tests.
- Run `node --check` on the static JavaScript files touched by the feature.
- Exercise the dashboard health endpoint after restarting it with `uv run python -m tini.ops.dashboard`.
- Run the full deterministic suite before implementation is considered complete.
