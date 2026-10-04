# Data Model: Threads Real Lead Scanner

## Threads Provider Result

An observed provider record supplied to the scanner.

- `post_id` or `reply_id`: stable source identity; required when the source exposes one.
- `author_id`: observed Threads author identity when available.
- `author_name`: observed display name when available.
- `profile_url`: observed author profile URL when available.
- `post_url`: canonical/source URL or another stable source reference.
- `text`: observed post/reply text; required for a lead candidate.
- `posted_at`: observed source timestamp when available.
- `retrieved_at`: timestamp captured by the adapter.
- `provider`: configured access path/provider identifier.
- `matched_keyword`: keyword matched against observed text.
- `access_state`: available, restricted, deleted, or unavailable.

Validation: no generated identity, URL, text, contact, or timestamp may be substituted for missing source values.

## Normalized RawLead

The existing scanner boundary representation used by the worker.

- `channel_id`: always `threads`.
- `external_post_id`: stable Threads post/reply identity.
- `external_author_id`: source author ID or empty when unavailable.
- `author_name`: source name or empty.
- `author_profile_url`: source profile URL or empty.
- `content_snippet`: source text, bounded to the existing storage limit.
- `posted_at`: source timestamp when parseable.
- `post_url`: source URL/reference.
- `raw_metadata`: provider, matched keyword, source verification, retrieval time, and validation context.

State: valid records may enter persistence; invalid records are skipped with a reason.

## Scan Job Outcome

Existing `scan_jobs` record plus scanner diagnostics.

- `RUNNING`: provider request is active.
- `COMPLETED`: provider completed and all returned records were handled without source errors; zero-result is allowed only here.
- `PARTIAL`: at least one valid record persisted or one source succeeded while other records/sources failed validation or access.
- `FAILED`: no valid scan result because provider/access/connector failed.

The job error field must distinguish provider unavailable, blocked/login/CAPTCHA, malformed result, timeout/rate limit, and validation skip where possible.

## CRM Provenance

Existing `social_leads` fields retain the normalized source facts:

- `channel_id = threads`
- `external_post_id`, `external_author_id`, `author_name`
- `author_profile_url`, `post_url`, `content_snippet`, `posted_at`, `scanned_at`
- `source_verified = 1` only for validated observed records
- `source_metadata` containing provider/matched keyword/retrieval context
- `ai_reason`, `intent_score`, `phone_number`, and `email` remain enrichment and must not overwrite source facts.

Deduplication key: `channel_id + external_post_id` for stable observed source identity.
