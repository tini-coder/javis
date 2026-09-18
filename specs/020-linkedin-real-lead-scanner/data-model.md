# Data Model: LinkedIn Real Lead Scanner

## LinkedIn Source

A configured source the operator is authorized to scan.

- `source_url` or source descriptor: the configured LinkedIn location.
- `source_kind`: the supported public or explicitly authorized source type.
- `keywords`: optional terms matched against observed source text.
- `limit`: maximum results for one job.
- `enabled`: whether the source is eligible for scanning.

Unsupported, non-LinkedIn, private, or inaccessible sources are rejected or reported as skipped; they do not yield records.

## Observed LinkedIn Result

A source-derived result before CRM enrichment.

- `channel_id`: always `linkedin`.
- `external_post_id` or stable source ID: copied from the source when available.
- `external_author_id`: copied from the source when available; empty when unavailable.
- `author_name`: source-observed value or empty.
- `author_profile_url`: source-observed URL or empty.
- `post_url`: canonical source URL when available.
- `content_snippet`: source-observed text only.
- `posted_at`: source timestamp when available; otherwise unknown, never invented.
- `source_type`: observed post/profile/comment type.
- `raw_metadata`: source descriptor, canonical URL, matched keyword, retrieval timestamp, source evidence status, and adapter version.

A result without enough stable identity to deduplicate remains eligible only if the product explicitly permits it; the default is to skip it and expose the reason rather than manufacture an ID.

## Live LinkedIn Lead

The persisted CRM representation of an observed result.

- Source fields above remain traceable and are not overwritten by enrichment.
- Existing `phone_number` and `email` fields are populated only when observed or extracted under the existing enrichment contract; absent values remain empty.
- Existing `intent_score`, `intent_level`, and `ai_reason` are enrichment and must be distinguishable from source content.
- Deduplication uses the stable LinkedIn source identity plus channel; it must not use generated random values.

## Demo LinkedIn Record

A seeded or fixture record used for UI/demo purposes.

- Must carry a demo/unverified marker or remain outside the live scan result set.
- Must not increment live scan counts or be represented as newly observed by a LinkedIn job.

## LinkedIn Scan Job

An execution record with explicit outcome semantics.

- `PENDING`, `RUNNING`, `COMPLETED`, or `FAILED` status.
- `leads_found_count` counts only newly persisted verified leads.
- Empty success is distinct from failure.
- Partial outcome records successful source results plus source-level errors/skips.
- Failure contains actionable reason and never implies that fabricated results were accepted.
