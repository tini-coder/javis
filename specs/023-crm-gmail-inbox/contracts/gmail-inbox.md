# Gmail Inbox Contracts

## `GET /api/crm/gmail/status`

Response:

```json
{"connected": true, "email": "person@example.com"}
```

When no valid token exists, `connected` is false and `email` is null.

## `POST /api/crm/gmail/connect`

Request:

```json
{}
```

Behavior: run Desktop OAuth server-side, save `.tini/gmail-token.json`, enable/record the Gmail integration, and return the connection status. Errors return a safe message without token contents.

## `POST /api/crm/gmail/disconnect`

Request:

```json
{}
```

Behavior: delete the cached Gmail token and return disconnected status. The endpoint is idempotent.

## `GET /api/crm/gmail/messages`

Query parameters: `q`, repeated `labelIds`, `pageToken`, and `maxResults`.

Response:

```json
{
  "messages": [{"id": "real-id", "threadId": "thread-id", "from": "...", "subject": "...", "snippet": "...", "labelIds": ["INBOX"]}],
  "nextPageToken": "cursor-or-null",
  "resultSizeEstimate": 1
}
```

The endpoint returns an error response when Gmail is disconnected or the API fails; it never fabricates rows.

## `GET /api/crm/gmail/labels`

Response:

```json
{"labels": [{"id": "INBOX", "name": "INBOX", "type": "system"}]}
```
