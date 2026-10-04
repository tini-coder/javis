# Data Model: TikTok Keyword Search Provider

## TikTok Search Configuration

- `keywords`: normalized, non-empty keyword list.
- `provider`: configured provider identifier, initially `tiktok_research_api`.
- `region_code`: optional supported filter.
- `start_date` / `end_date`: optional Research API date window.
- `result_limit`: bounded maximum results per job.
- `source_urls`: retained only for backward-compatible fixture/config migration; not required by the keyword-only UI.

## Observed TikTok Video

- `video_id`: required stable TikTok source identity.
- `share_url`: canonical/source URL when returned.
- `video_description`: source-observed text.
- `username`: source-observed author when returned.
- `create_time`: provider source timestamp when returned.
- `matched_keyword`: query that returned the result.
- `provider`: provider name.
- `retrieved_at`: local retrieval timestamp.
- `data_freshness`: archived/provider metadata, not a claim of real-time state.

A record without `video_id` and source content is rejected.

## TikTok Scan Job

- `RUNNING`, `COMPLETED`, `PARTIAL`, or `FAILED`.
- `leads_found_count`: newly persisted verified videos only.
- Provider/auth/scope/quota errors are stored as actionable, redacted messages.
- Empty success is distinct from unavailable provider.
- Pagination stops at configured result/request limits.

## Social Lead Provenance

The existing lead row retains observed TikTok fields and stores provider/query/retrieval metadata separately from AI intent/contact enrichment.
