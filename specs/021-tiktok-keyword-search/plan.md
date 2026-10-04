# Implementation Plan: TikTok Keyword Search Provider

**Branch**: `feature/tiktok-keyword-search`  
**Date**: 2026-09-17  
**Spec**: [spec.md](spec.md)

## Summary

Add a TikTok Playwright scanner behind the existing scanner contract, keep TikTok configuration keyword-only, and preserve source evidence for every accepted video. It uses a dedicated browser profile, bounded search requests, and explicit error states. When public access is unavailable, the scan fails closed and never bypasses login/CAPTCHA or fabricates results.

## Technical Context

- Existing `BaseSocialScanner`, `RawLead`, worker registry, SQLite CRM storage, and scan-job dashboard.
- Crawlee's Playwright crawler opens bounded public TikTok search pages using a dedicated persistent profile.
- TikTok markup and public accessibility can change; UI must communicate login/CAPTCHA and browser failures.
- No credentials, cookies, or profile contents may be stored in source control, test fixtures, logs, or browser-visible HTML.
- Deterministic tests inject observed search records and never call TikTok.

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
 tini/services/scanners/tiktok.py
 tini/services/scanners/worker.py
 tini/ops/social_leads.py
 tini/ops/dashboard.py
 tini/ops/static/js/views.js
 tests/test_social_leads.py
 tests/fixtures/tiktok.py
```

**Structure Decision**: Keep browser collection separate from normalization so the scanner remains readable and can be tested against a fake searcher without network access.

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
