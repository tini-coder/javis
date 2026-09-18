# Implementation Plan: TikTok Keyword Search Provider

**Branch**: `feature/tiktok-keyword-search`  
**Date**: 2026-09-17  
**Spec**: [spec.md](spec.md)

## Summary

Add a TikTok Search API provider behind the existing scanner contract, migrate TikTok configuration to keyword-only, and preserve source evidence for every accepted video. The provider will use approved TikTok Research API credentials, bounded pagination, and explicit error states. When credentials or approval are absent, the scan fails closed and never falls back to HTML scraping or synthetic results.

## Technical Context

- Existing `BaseSocialScanner`, `RawLead`, worker registry, SQLite CRM storage, and scan-job dashboard.
- Official TikTok Research API video query uses bearer access tokens, keyword query conditions, cursors/search IDs, and a maximum of 100 videos per request.
- TikTok Research API data is archived and may lag current public data; UI must communicate freshness.
- Research API access requires TikTok approval and is not guaranteed for commercial use cases.
- No credentials or tokens may be stored in source control, test fixtures, logs, or browser-visible HTML.
- Deterministic tests inject an HTTP client/provider response and never call TikTok.

## Project Structure

```text
specs/021-tiktok-keyword-search/
  spec.md
  plan.md
  research.md
  data-model.md
  contracts/tiktok-search.md
  tasks.md

tini/config.py
 t ini/services/scanners/tiktok.py
 tini/services/scanners/tiktok_api.py
 tini/services/scanners/worker.py
 tini/ops/social_leads.py
 tini/ops/dashboard.py
 tini/ops/static/js/views.js
 tests/test_social_leads.py
 tests/fixtures/tiktok.py
```

**Structure Decision**: Keep provider transport separate from normalization so the scanner remains readable and can be tested against a fake provider without network access.

## Constitution Check

| Principle | Assessment |
|---|---|
| Clear, readable core | PASS: provider transport and normalization have separate ownership. |
| No new default dependency | PASS: use stdlib HTTP; credentials are optional configuration. |
| Honest external behavior | PASS: no provider means explicit failure, not a fallback. |
| Deterministic release gate | PASS: tests inject responses and never require TikTok credentials. |
| Privacy/platform boundaries | PASS: official public-data query only; no write actions or bypassing. |
| Optional footprint | PASS: TikTok API capability remains opt-in behind configuration. |

## Data Flow

1. Operator saves TikTok keywords; source URL input is not required.
2. Worker invokes the TikTok provider with bounded query/pagination settings.
3. Provider validates response/error, maps video records, and returns observed results plus retrieval metadata.
4. Scanner verifies stable IDs/URLs/content, filters and deduplicates results, then emits `RawLead`.
5. Existing worker scores/enriches and persists verified leads with provider provenance.
6. Dashboard displays result count, provider freshness, and explicit setup/quota/error states.

## Validation Strategy

- Fixture tests for API request body, auth/error mapping, pagination, normalization, evidence, dedupe, limits, and no-fallback behavior.
- Existing URL metadata tests remain for backward compatibility during migration.
- UI contract test confirms TikTok source field is absent and freshness/setup copy is present.
- Python/JS syntax checks and focused social tests, followed by the deterministic release gate when dependencies are available.
