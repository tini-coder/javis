# Data Model: Facebook Group Comment Scanner

## Facebook Browser Session

- `profile_path`: local persistent browser profile location; never sent to the model.
- `status`: `DISCONNECTED`, `READY`, `LOGIN_REQUIRED`, `BLOCKED`, or `ERROR`.
- `account_label`: non-secret display label when available.
- `checked_at`: last session health-check time.

## Facebook Group Source

- `group_url`: validated `facebook.com/groups/...` URL.
- `group_id`: observed platform ID when available.
- `keywords`: normalized match terms.
- `limit`: maximum accepted comments per job.

## Observed Facebook Comment

- `comment_id`: required real platform comment ID.
- `post_id`: real parent post ID when available.
- `author_id`: real author ID when available.
- `author_name`: observed display name or empty when unavailable.
- `content`: observed comment text only.
- `comment_url`: source URL when available.
- `post_url`: parent post URL when available.
- `group_url`: configured/observed Group URL.
- `posted_at`: observed source timestamp when available.
- `retrieved_at`: local scan timestamp.
- `source_verified`: true only after source identity/evidence validation.
- `raw_metadata`: source IDs, selector/evidence state, scan page, and session context without credentials.

## Facebook Comment Lead

The existing `social_leads` row stores the normalized comment as `source_type=COMMENT`, uses the real comment ID for `external_post_id`, and keeps source metadata separate from AI intent/contact enrichment.

## Scan Job

- `RUNNING`, `COMPLETED`, `PARTIAL`, or `FAILED`.
- `leads_found_count`: newly persisted verified comments.
- `error_message`: redacted actionable session/source error.
- Validation skips are counted and reported without creating leads.
