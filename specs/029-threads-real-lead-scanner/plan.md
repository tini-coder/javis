# Implementation Plan: Threads Real Lead Scanner

**Branch**: `029-threads-real-lead-scanner` | **Date**: 2026-09-20 | **Spec**: [spec.md](spec.md)

## Summary

Replace the current synthetic Threads scanner with a bounded, source-faithful adapter behind the existing `#crm/scan` and scan-job worker. The implementation accepts only an explicitly authorized Threads access path, normalizes observed records, preserves provenance and stable identity, deduplicates by real source identity, and fails closed when access or data quality is insufficient.

## Technical Context

**Language/Version**: Python 3.10+ managed with `uv`; browser JavaScript without a build step

**Primary Dependencies**: Existing stdlib worker/SQLite pipeline and an authorized Threads provider/browser adapter injected at the scanner boundary; no new default dependency assumed

**Storage**: Existing SQLite `social_channels`, `scan_jobs`, and `social_leads` tables

**Testing**: pytest deterministic fixture tests, scanner contract tests, worker persistence tests, dashboard contract tests, `make gate`

**Target Platform**: Local Linux dashboard at `#crm/scan`

**Project Type**: Local web dashboard with bounded social-source worker adapters

**Performance Goals**: Respect per-job result and timeout limits; no unbounded pagination or retry loop

**Constraints**: Source-faithful data only, no synthetic fallback, authorized access only, no Threads write actions, preserve existing CRM workflow, no new dependency without approval

**Scale/Scope**: One Threads channel, configured keywords/source URLs, bounded live result set, one scan job at a time per existing worker behavior

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Legibility & Four-Pillar Architecture**: PASS. Threads remains an edge scanner adapter and does not alter loop, memory, or gateway pillars.
- **II. Deterministic Evals**: PASS. Fixture tests cover normalization, no-fabrication, persistence, deduplication, limits, and failure states without live Threads access.
- **III. Footprint Ladder**: PASS. Extend the existing scanner/worker path; no new default dependency is required.
- **IV. Local-First & Data Protection**: PASS. Credentials/session state remain in the authorized connector/browser profile and are not committed or logged.
- **UI surface standards**: PASS. Reuse existing scan-page controls and avoid adding emoji/UI noise.
- **V. Protected main / shipping**: PASS. Implementation remains on the feature branch and must pass `make gate` before PR.

## Project Structure

```text
specs/029-threads-real-lead-scanner/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/threads-scanner.md
└── tasks.md

tini/services/scanners/threads.py       # source adapter and normalization
tini/services/scanners/worker.py        # verified persistence/failure integration
tini/ops/static/js/views.js              # scan-page Threads configuration/status copy if required
tests/test_social_leads.py               # worker and shared persistence coverage
tests/test_threads_scanner.py            # Threads adapter fixtures and contracts
tests/fixtures/threads.py                # deterministic observed payloads
```

**Structure Decision**: Keep source retrieval and normalization in `ThreadsScanner`, persistence and shared scoring in the existing worker, and adjust the current scan UI only where it claims or exposes unsupported behavior.

## Phase 0 Research Decisions

- **Access boundary**: Use an explicit injected provider/browser adapter contract. The repository has no trustworthy Threads connector, so production reports unavailable until one is configured.
- **Identity**: Require a real Threads post/reply identifier where the source exposes one, plus a source URL or stable reference and observed content. Never derive platform IDs from Python `hash()` or loop indexes.
- **Source fields**: Copy source-observed name, author ID, text, URL, timestamp, and metadata exactly where available; leave missing values empty.
- **Filtering**: Apply keyword matching to observed source text only, normalize case/whitespace without mutating stored source text, and deduplicate by channel plus stable identity.
- **Failure states**: Distinguish empty-success from unavailable/blocked/malformed/partial outcomes through existing scanner diagnostics and scan-job status.
- **Compliance**: Do not bypass login walls/CAPTCHA, collect private content, or add write actions.

## Phase 1 Design Summary

- `data-model.md` defines provider results, normalized `RawLead`, scan outcomes, and CRM provenance fields.
- `contracts/threads-scanner.md` defines the injected provider and normalization contract plus failure semantics.
- `quickstart.md` defines fixture-only validation and optional live smoke validation.
- `tasks.md` is dependency ordered by user story; implementation must not begin until approved.

## Post-Design Constitution Check

- **Legibility**: PASS. Connector, normalization, worker persistence, and UI status remain separate.
- **Deterministic validation**: PASS. No test requires Threads credentials, network, or a live browser.
- **Footprint/local-first/UI constraints**: PASS. No default dependency, no secret logging, no private-data bypass, and no unrelated dashboard rewrite.

## Complexity Tracking

No constitution violations identified.
