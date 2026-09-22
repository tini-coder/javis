# Threads Scanner Contract

## Provider Boundary

The Threads scanner consumes an authorized provider/browser adapter. The adapter returns observed records or a typed/actionable source error. It must not return generated sample data.

Input:

- normalized keyword list
- configured source descriptors/URLs
- bounded result limit
- bounded timeout/retry settings owned by the adapter/worker

Output record:

```json
{
  "post_id": "threads-post-123",
  "author_id": "author-456",
  "author_name": "Observed name",
  "profile_url": "https://www.threads.net/@observed",
  "post_url": "https://www.threads.net/@observed/post/123",
  "text": "Observed source text",
  "posted_at": "2026-09-20T10:00:00Z",
  "retrieved_at": "2026-09-20T10:01:00Z",
  "provider": "authorized-threads-provider",
  "matched_keyword": "marketing"
}
```

Rules:

- `text` must be observed source text and must match the configured keyword after normalization.
- `post_id`/`reply_id` must come from the provider; loop/index/hash IDs are invalid.
- `post_url` or a stable source reference must be retained when available.
- Missing optional source fields remain empty.
- Records lacking sufficient identity or evidence are skipped and reported.
- Repeated identities are deduplicated before CRM persistence.

## Failure Contract

The adapter must expose a non-success condition for:

- connector/provider unavailable;
- login wall, CAPTCHA, permission denial, or private source;
- timeout, rate limit, or bounded retry exhaustion;
- malformed response or record validation failure.

A provider failure must not be converted into `COMPLETED` with zero results. Valid records may persist only when the final job is marked `PARTIAL` if any source/record failure occurred.

## CRM Contract

Validated records become `RawLead` values with `channel_id = "threads"` and `source_verified = true` metadata. The worker applies existing intent/contact enrichment after source fields are captured. No write action to Threads is part of this contract.
