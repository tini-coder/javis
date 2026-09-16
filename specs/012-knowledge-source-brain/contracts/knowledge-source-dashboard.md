# Knowledge Source Dashboard Contract

## Access

- `memory.read` is required to view the knowledge source list, source details, search results, and preparation history.
- `memory.write` is required to create, edit, group, refresh, enable, disable, retry, or remove sources.
- Unauthorized requests return the existing dashboard permission-denied response shape.

## Read Operations

### List sources

`GET /api/knowledge/sources`

Response:

```json
{
  "sources": [
    {
      "id": "source-1",
      "title": "Product handbook",
      "source_type": "text",
      "origin": "Internal handbook",
      "group_id": "group-1",
      "status": "READY",
      "current_version_id": "source-1-v2",
      "updated_at": "2026-09-16T12:00:00"
    }
  ]
}
```

### Get source detail

`GET /api/knowledge/sources/{source_id}`

The response includes source metadata, current content, current version, preparation history, and prior version summaries. Removed sources remain readable for historical citation review.

### Search knowledge

`GET /api/knowledge/search?q={query}`

Response:

```json
{
  "query": "refund window",
  "results": [
    {
      "source_id": "source-1",
      "source_version_id": "source-1-v2",
      "source_title": "Product handbook",
      "passage_id": "passage-7",
      "passage_text": "Refunds are available within 30 days...",
      "location": "Returns > Refunds"
    }
  ]
}
```

Only passages from `READY` sources are returned.

## Write Operations

### Create source

`POST /api/knowledge/sources`

The request MUST be `multipart/form-data` with a `file` field and an optional `group_id` field. Version 1 accepts UTF-8 `.txt` and `.md` files only; the filename becomes the default source title.

Returns the source with `status: "PENDING"` and a preparation identifier. Invalid input returns a user-readable validation error and creates no source.

### Update source

`PUT /api/knowledge/sources/{source_id}`

Updates metadata or content. Content changes create a new version and move the source to `PENDING`; metadata-only changes preserve the current ready version.

### Change lifecycle

`POST /api/knowledge/sources/{source_id}/action`

Payload:

```json
{ "action": "enable" }
```

Supported actions: `enable`, `disable`, `retry`, `remove`.

- `enable` restores retrieval only when a successful current version exists.
- `disable` keeps the source visible but excludes it from retrieval.
- `retry` starts preparation for the latest failed version.
- `remove` excludes the source from future retrieval while preserving historical citations.

### Group management

`GET /api/knowledge/groups`

`POST /api/knowledge/groups`

`PUT /api/knowledge/groups/{group_id}`

`DELETE /api/knowledge/groups/{group_id}`

Deleting a group leaves its sources intact and ungrouped.

## Agent Answer Contract

When a response uses knowledge sources, the recorded answer metadata contains citations with:

- source title;
- source and version identifiers;
- supporting passage text;
- optional location context.

When no available source supports the answer, the response must not fabricate a citation and must distinguish unsupported reasoning from source-backed information.

## Failure Behavior

- A failed source preparation does not fail other source preparations.
- A search failure returns a user-visible error without deleting source data.
- A missing source returns a not-found response.
- Duplicate retry requests for the same source version are idempotent.
