# Implementation Plan: Facebook Group Comment Scanner Page

**Branch**: `feature/facebook-group-comment-scanner`  
**Date**: 2026-09-17  
**Spec**: [spec.md](spec.md)

## Summary

Add a dedicated `Facebook` view under the existing `SOCIAL` navigation and replace the unsafe Facebook scanner fallback behavior with a bounded, session-backed Group comment adapter. The adapter will use Playwright against one configured Group URL, extract only source-observed comments with real IDs/URLs, and feed verified comments into the existing lead scoring and persistence pipeline.

The implementation must keep authentication in a persistent local browser profile, never send credentials to the model, and fail closed on login walls, CAPTCHA, access errors, selector failures, and missing source identity.

## Technical Context

- Existing dashboard is a classic global-scope JavaScript app with hash subroutes such as `#crm/youtube`.
- Existing scanner boundary is `BaseSocialScanner` and existing worker persists `RawLead` into `social_leads`.
- Existing Facebook adapter uses Crawlee/Playwright but currently has a random-ID fallback that this feature must not reuse.
- Existing `scan_jobs` records job status and errors; existing `source_verified`, `source_metadata`, and `is_demo` fields can carry provenance.
- Deterministic tests must inject page/browser fixtures or an adapter seam and must not require Facebook credentials.

## Project Structure

```text
specs/022-facebook-group-comment-inbox/
  spec.md
  plan.md
  research.md
  data-model.md
  contracts/facebook-group.md
  tasks.md
  quickstart.md

tini/ops/static/index.html
 tini/ops/static/js/main.js
 tini/ops/static/js/views.js
 tini/services/scanners/facebook.py
 tini/services/scanners/facebook_session.py
 tini/services/scanners/worker.py
 tini/ops/dashboard.py
 tests/test_social_leads.py
 tests/fixtures/facebook_group.py
```

**Structure Decision**: Keep browser-session ownership and comment extraction in a Facebook-specific adapter, keep normalization/persistence compatible with `RawLead`, and keep the new page as a focused view rather than creating a second dashboard application.

## Constitution Check

| Principle | Assessment |
|---|---|
| Clear, readable core | PASS: session, extraction, and persistence boundaries remain explicit. |
| No fabricated lead data | PASS: real source IDs are mandatory and random fallback is removed from this path. |
| No new default dependency | PASS: reuse the already-installed optional Playwright/Crawlee stack. |
| Deterministic release gate | PASS: fixture page adapters test parsing without a live Facebook account. |
| Privacy and authorization | PASS: only the connected browser session's visible content is read; no credentials enter prompts. |
| Footprint discipline | PASS: one new page and adapter extend existing social scan behavior. |

## Data Flow

1. Operator opens `#crm/facebook`, connects/checks a local Facebook browser profile, and configures one Group URL plus keywords.
2. The page submits a bounded scan job for channel `facebook`.
3. The adapter validates the Group URL, opens it with the authorized browser profile, detects session/access state, and extracts visible post/comment DOM records.
4. Normalization rejects records missing real comment identity or source evidence, then emits verified `RawLead` records with comment metadata.
5. The existing worker deduplicates by the real comment ID, applies intent/contact enrichment, and persists provenance.
6. The page displays verified results and explicit empty/partial/blocked/failed outcomes.

## Validation Strategy

- Fixture tests for navigation contract, URL validation, login/access markers, comment extraction, real IDs, keyword matching, dedupe, limits, partial errors, and no-random-ID behavior.
- Worker tests for persistence and source metadata.
- `node --check` for the new hash view and focused deterministic tests.
- Full release gate is expected to include unrelated pre-existing worktree failures; report them separately.
