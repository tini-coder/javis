# Data Model: Knowledge Source Brain

## Knowledge Source

Represents a user-managed body of information that may be used by the agent.

| Field | Type | Rules |
|---|---|---|
| `id` | stable identifier | Required; unchanged across edits and retries |
| `title` | text | Required; non-empty after trimming |
| `source_type` | enum | `text` or a supported document-like type in v1 |
| `origin` | text | Optional user-facing origin or reference |
| `group_id` | identifier | Optional link to a Knowledge Group |
| `status` | enum | `PENDING`, `READY`, `FAILED`, `DISABLED`, or `REMOVED` |
| `current_version_id` | identifier | Points to the latest successfully prepared version |
| `created_at` | timestamp | Set when the source is created |
| `updated_at` | timestamp | Changes on metadata or version updates |
| `last_error` | text | Empty unless the latest preparation failed |
| `created_by` | user identifier | Required for authorization and audit context |

## Source Version

An immutable revision of a source's content and searchable representation.

| Field | Type | Rules |
|---|---|---|
| `id` | stable identifier | Required; referenced by citations and results |
| `source_id` | identifier | Required link to Knowledge Source |
| `version_number` | positive integer | Increases monotonically per source |
| `content` | text | Original normalized content for inspection |
| `content_fingerprint` | text | Used to detect duplicate versions |
| `prepared_at` | timestamp | Set only after successful preparation |
| `created_at` | timestamp | Set when the revision is accepted |

A source version is immutable after preparation. An edit creates a new version rather than overwriting the old one.

## Knowledge Passage

A searchable segment of a prepared Source Version.

| Field | Type | Rules |
|---|---|---|
| `id` | stable identifier | Required; unique within the source index |
| `version_id` | identifier | Required link to Source Version |
| `sequence` | integer | Preserves order within the source |
| `text` | text | Non-empty searchable passage |
| `location` | text | Optional heading, page, paragraph, or line context |

Passages from non-ready versions MUST NOT be returned by retrieval.

## Knowledge Group

A user-defined organizational label.

| Field | Type | Rules |
|---|---|---|
| `id` | stable identifier | Required |
| `name` | text | Required and unique for the owning user |
| `description` | text | Optional |
| `created_at` | timestamp | Set on creation |
| `updated_at` | timestamp | Changes when the group is renamed or described |

Deleting a group does not delete its sources; sources become ungrouped.

## Knowledge Result

A retrieval result returned to the working-memory assembler or direct search view.

| Field | Type | Rules |
|---|---|---|
| `source_id` | identifier | Required |
| `source_version_id` | identifier | Required; identifies the exact source revision |
| `source_title` | text | Required for display and citations |
| `passage_id` | identifier | Required when a passage match exists |
| `passage_text` | text | Required for a supported claim |
| `location` | text | Optional location context |
| `relevance` | numeric value | Used for ordering, not shown as a claim of certainty |

## Knowledge Citation

A durable reference attached to an answer.

| Field | Type | Rules |
|---|---|---|
| `answer_id` | identifier | Links to the recorded assistant answer |
| `source_id` | identifier | Required |
| `source_version_id` | identifier | Required and immutable |
| `passage_id` | identifier | Required when available |
| `source_title` | text | Snapshot for readable historical display |
| `passage_text` | text | Snapshot sufficient to verify the claim |
| `created_at` | timestamp | Set when the answer is recorded |

## Source Preparation Run

Tracks each attempt to make a source version available.

| Field | Type | Rules |
|---|---|---|
| `id` | identifier | Required |
| `source_id` | identifier | Required |
| `version_id` | identifier | Required |
| `status` | enum | `PENDING`, `READY`, or `FAILED` |
| `started_at` | timestamp | Set at attempt start |
| `finished_at` | timestamp | Set when complete |
| `error_message` | text | Required for failed runs, empty otherwise |

## Relationships and State Rules

- One Knowledge Source has many Source Versions; only one successful version is current for retrieval.
- One Source Version has many Knowledge Passages.
- One Knowledge Group has zero or more Knowledge Sources.
- One answer has zero or more Knowledge Citations.
- `PENDING -> READY` on successful preparation.
- `PENDING -> FAILED` on a preparation error.
- `FAILED -> PENDING` on retry.
- `READY <-> DISABLED` through explicit user enable/disable actions.
- Any active source may become `REMOVED`; its historical versions and citations remain readable, but future retrieval excludes it.
