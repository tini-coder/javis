# Research: TikTok Keyword Search Provider

## Decision: Prefer TikTok Research API video query

TikTok's official Research API supports public video queries by keyword, returns a cursor/search ID for pagination, and caps one request at 100 records. It is the only evaluated path that gives the feature a documented keyword query contract and source IDs without inventing results.

**Alternatives considered**:

- Render TikTok search HTML with Playwright: rejected because the current public page returned a server-error shell with no video links in this environment.
- Search engines: rejected because they did not return stable TikTok video URLs for the tested Vietnamese query.
- Unofficial scraping libraries: rejected for reliability, policy, and provenance risk.

## Decision: Treat approval and eligibility as a hard prerequisite

TikTok requires an approved Research Tools project, client key/secret, and access token. Its FAQ states that a developer account alone is insufficient, approval/scope errors can occur, and creator/advertiser/commercial users may not qualify. The product must report unavailable access rather than silently degrade.

## Decision: Keep tokens out of Tini state and UI

The provider should read a bearer token or token source from environment/configuration. It must redact authorization headers, avoid logging tokens, and return user-safe setup errors.

## Decision: Preserve archived-data freshness honestly

TikTok documents that Research API video data is archived; new videos can take up to 48 hours to appear and some statistics can take up to 10 days to update. The scan result must retain retrieval time and provider name and the UI must not label it real-time.
