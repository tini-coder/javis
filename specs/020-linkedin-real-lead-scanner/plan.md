# Implementation Plan: LinkedIn Real Lead Scanner

**Branch**: `feature/linkedin-real-lead-scanner`  
**Date**: 2026-09-17  
**Spec**: [spec.md](spec.md)

## Summary

Add a LinkedIn-specific scanner that returns only source-observed results from an authorized, bounded source. Reuse the existing `BaseSocialScanner`/`RawLead` and worker pipeline, but make channel selection fail closed so an unregistered LinkedIn scan cannot silently run another platform adapter. Preserve source provenance and explicit source-level outcomes through persistence and the existing dashboard.

The first implementation should use deterministic source fixtures in tests and a real-source adapter boundary in production. It must not add synthetic fallback data, random IDs, guessed contact fields, or private-access/circumvention behavior.

## Technical Context

- Python 3.11+ and the existing stdlib dashboard/SQLite stack.
- Existing scanner boundary: `tini/services/scanners/base.py`.
- Existing worker registry and persistence: `tini/services/scanners/worker.py`.
- Existing normalized lead record: `RawLead`, including `post_url` and `raw_metadata`.
- Existing scan job state: `scan_jobs`; existing CRM storage: `social_leads`.
- Existing channel configuration and controls: `tini/db.py` and `tini/ops/static/js/views.js`.
- Deterministic tests must inject fixtures/fetchers and must not require LinkedIn network access or credentials.

## Project Structure

```text
specs/020-linkedin-real-lead-scanner/
  spec.md
  research.md
  data-model.md
  contracts/linkedin-scanner.md
  tasks.md

tini/services/scanners/
  base.py
  linkedin.py
  worker.py

tini/db.py

tini/ops/dashboard.py

tini/ops/static/js/views.js

tests/test_social_leads.py
```

**Structure Decision**: Keep LinkedIn as one scanner adapter behind the existing scanner contract, with only the smallest worker/database/dashboard changes needed to preserve provenance and make failures visible.

## Constitution Check

| Principle | Assessment |
|---|---|
| Clear, readable core | PASS: one adapter and explicit source/result contracts keep the path legible. |
| No fabricated behavior | PASS: empty/error results are first-class; no generated fallback records. |
| No new default dependency without discussion | PASS: reuse the existing scanner boundary and optional access mechanism; no default SDK is assumed by the spec. |
| Deterministic release gate | PASS: all tests use fixtures or injected fetchers and do not depend on LinkedIn network access. |
| Opt-in external access | PASS: scanning requires configured, authorized sources and remains bounded. |
| Privacy and platform boundaries | PASS: no private scraping, CAPTCHA bypass, posting, messaging, or access circumvention. |

## Data Flow

1. An operator configures LinkedIn source descriptors and keywords in the existing channel configuration.
2. The scan job resolves `channel_id="linkedin"` to the LinkedIn adapter explicitly; unknown channels fail rather than falling back to Facebook.
3. The adapter reads only allowed source content, validates that the returned identity/URL belongs to LinkedIn, applies keyword matching to observed text, and emits normalized results with provenance.
4. The existing worker scores and extracts contacts only as enrichment, deduplicates on stable source identity, and persists verified leads.
5. The dashboard reports verified count plus empty, partial, skipped, or failed source outcomes without presenting demo rows as new scan output.

## Validation Strategy

- Fixture-driven scanner tests for source validation, normalization, keyword filtering, stable IDs, missing fields, limits, and no-fabrication behavior.
- Worker tests for explicit LinkedIn registry selection, no cross-channel fallback, persistence, deduplication, and provenance retention.
- Scan-job tests for empty, blocked, partial, and failed outcomes.
- Seed/data tests proving demo LinkedIn rows are not counted as live scan output.
- `python -m py_compile` and `node --check` only for touched files; run focused deterministic tests and the repository release gate when the environment has the test dependencies.
