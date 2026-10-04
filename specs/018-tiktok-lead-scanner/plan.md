# Implementation Plan: TikTok Lead Scanner

**Branch**: `018-tiktok-lead-scanner` | **Date**: 2026-09-17 | **Spec**: [spec.md](spec.md)

## Summary

Replace the placeholder TikTok scanner with a bounded public-source adapter that
returns normalized `RawLead` records. Reuse the existing scan worker, CRM
database, intent scorer, permissions, and configuration UI. Keep deterministic
tests fixture-driven and leave LinkedIn out of scope.

## Technical Context

- Python 3.11+, stdlib HTTP/server code, existing `BaseSocialScanner` contract.
- Existing scanner registry: `tini/services/scanners/worker.py`.
- Existing CRM persistence/scoring: `social_leads`, `RawLead`, and
  `score_lead_intent`.
- TikTok MVP uses stdlib HTTP plus public HTML metadata so deterministic tests
  and installs do not depend on Crawlee/Playwright; a browser adapter can be
  added later if public metadata is insufficient.
- No new default dependency; the scanner must fail clearly when the optional
  browser dependency is unavailable.
- No TikTok login automation, private data collection, write actions, or CAPTCHA
  bypassing.

## Architecture

- `tini/services/scanners/tiktok.py`: implement public-page fetching, bounded
  requests, metadata parsing, keyword filtering, stable result normalization,
  and source errors.
- `tini/services/scanners/worker.py`: preserve the existing registry and worker
  pipeline; only adjust error/result reporting if needed.
- `tini/ops/static/js/views.js`: preserve the existing TikTok channel controls;
  only add UI behavior if scan state needs a TikTok-specific message.
- `tests/test_social_leads.py`: add deterministic TikTok fixtures and contract
  tests without network access.

## Data Flow

1. User configures TikTok public URLs and keywords in the existing CRM screen.
2. The worker passes those values to `TikTokScanner.scan_channel`.
3. The scanner extracts public results, filters keywords, and emits `RawLead`.
4. The worker applies contact extraction, intent scoring, dedupe, and SQLite
   persistence exactly as it does for Facebook.
5. The dashboard refreshes existing channel and lead views.

## Constitution Check

- Core stays legible: one scanner adapter and focused tests.
- No new default dependency or core tool.
- Network behavior is opt-in and the release gate remains deterministic.
- Private-content access and account automation are explicitly excluded.

## Validation

- Fixture-driven scanner tests for normalization, filtering, limits, and source
  failures.
- Existing CRM worker tests for scoring and deduplication.
- `node --check` only if frontend code changes.
- Focused social-lead tests followed by `make gate`.