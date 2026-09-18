# TikTok Keyword Search Contract

## Request

A provider request contains normalized keywords, optional supported filters, a bounded page size, and a pagination cursor/search ID when continuing a query. Authorization is supplied out of band and never included in UI payloads or logs.

## Response

A successful response contains zero or more observed video records and provider freshness metadata. Each accepted record must include a stable TikTok video ID and source content; share URL, username, and create time are preserved when returned.

## Error States

- `provider_unconfigured`: credentials or approved provider missing.
- `unauthorized`: token invalid, expired, or scope not approved.
- `quota_exceeded`: provider quota/rate limit reached.
- `provider_unavailable`: timeout or upstream outage.
- `malformed_response`: response cannot be validated.
- `partial`: some pages/results were accepted and another page failed.

No error state may create synthetic leads.
