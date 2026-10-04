# Research: CRM Gmail Inbox

## Decision: Reuse the existing Gmail adapter

`tini/ops/gmail.py` already owns OAuth, credential refresh, token storage, message listing, labels, and message detail. The page should call these functions through dashboard routes rather than introducing a second Gmail client.

**Rationale**: Keeps token handling server-side and preserves the existing `.tini/gmail-token.json` contract.

**Alternative considered**: Add Gmail API calls directly in browser JavaScript. Rejected because it would expose credentials and duplicate pagination/error handling.

## Decision: Use the existing Connections registry for enablement

`TINI_GMAIL=1` remains the opt-in switch and the `gcal` extra remains the dependency boundary. OAuth success should persist the token and record connection health through the existing integration mechanisms.

**Rationale**: Matches Google Calendar, Drive, and YouTube connection conventions.

**Alternative considered**: Make Gmail implicitly enabled whenever a token exists. Rejected because integrations are intentionally opt-in.

## Decision: Status-first Inbox loading

The Inbox requests `/api/crm/gmail/status` before `/messages`. It requests messages only when status reports connected.

**Rationale**: Prevents confusing disabled/not-connected errors and guarantees no fake email rows.

**Alternative considered**: Request messages immediately and interpret the 400 response in the UI. Rejected because it creates avoidable errors and makes the disconnected state noisy.

## Decision: Cursor pagination

The UI stores Gmail's `nextPageToken` and sends it back as `pageToken`; changing search or labels resets the list and cursor.

**Rationale**: This matches Gmail API semantics and the existing backend signature.
