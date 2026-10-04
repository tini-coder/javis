# Data Model: CRM Gmail Inbox

## Gmail Connection

- `connected: bool`: whether cached OAuth credentials are currently valid.
- `email: string | null`: account email when available from the token claims.
- `token_path`: server-only `.tini/gmail-token.json`; never sent to the browser.
- `enabled`: integration setting controlled by `TINI_GMAIL`.

States: disconnected, connecting, connected, expired/error.

## Gmail Message Row

- `id`: real Gmail message ID, preserved from the API.
- `threadId`: real Gmail thread ID.
- `from`, `to`, `subject`, `date`: metadata headers.
- `snippet`: Gmail-provided preview text.
- `labelIds`: Gmail label IDs.

Rows are display-only in the MVP. No local message copy or generated IDs are introduced.

## Inbox Query State

- `q`: Gmail search syntax string.
- `labelIds`: selected Gmail label IDs.
- `pageToken`: opaque cursor returned by Gmail.
- `maxResults`: bounded page size, default 50.
- `messages`: rows currently displayed for the active query.
- `nextPageToken`: cursor for the next page, or null.

Changing `q` or `labelIds` clears `messages` and `pageToken` before fetching.
