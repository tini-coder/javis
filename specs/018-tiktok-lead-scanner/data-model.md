# Data Model: TikTok Lead Scanner

The feature reuses existing entities and adds no database tables.

## TikTok Source

- `channel_id`: fixed value `tiktok`.
- `target_keywords`: existing JSON list on `social_channels`.
- `target_sources`: existing JSON list of public URLs on `social_channels`.

## RawLead

- `channel_id`: `tiktok`.
- `external_post_id`: stable public result identifier when available.
- `external_author_id`: stable author identifier when available.
- `author_name`, `author_profile_url`: public author metadata.
- `content_snippet`: matched public text.
- `post_url`: source/result URL.
- `posted_at`: parsed public timestamp or scan time when unavailable.
- `source_type`: `POST` or `COMMENT`.
- `raw_metadata`: source URL and matched keyword for traceability.

## SocialLead

The existing worker enriches `RawLead` with extracted phone/email, intent score,
intent level, scan timestamp, and persisted channel/segment associations.

## Scan Job

The existing `scan_jobs` record remains the source of status, timestamps, result
count, and error details. A failed source must be represented in the job error
without generating a synthetic lead.