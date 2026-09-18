# Feature Specification: LinkedIn Real Lead Scanner

**Feature Branch**: `feature/linkedin-real-lead-scanner`
**Created**: 2026-09-17
**Status**: Draft
**Input**: "lên spec cho chức năng scan linkedin, kết quả tra về thật ko bịa"

## Overview

Add LinkedIn scanning to the existing Social Lead Scanner with a strict truthfulness contract: a result may enter the CRM only when it was observed in an allowed LinkedIn source during the scan. The system must prefer zero results or an explicit source error over plausible-looking generated, seeded, or cross-channel data.

The first release is limited to LinkedIn content the configured access method is authorized to read. It does not bypass login walls, CAPTCHA, rate limits, privacy controls, or LinkedIn restrictions.

## User Scenarios & Testing

### User Story 1 - Scan Authorized LinkedIn Sources (Priority: P1)

As a sales operator, I want to scan configured LinkedIn sources for buying-intent content so that the CRM receives current LinkedIn leads rather than sample records or guesses.

**Why this priority**: The core value is trustworthy source retrieval; without it, downstream scoring and CRM display are misleading.

**Independent Test**: Configure a LinkedIn source represented by a deterministic fixture, run a scan, and verify that every returned lead matches content and identity from that source.

**Acceptance Scenarios**

1. **Given** a valid, authorized LinkedIn source and keywords, **When** the user starts a scan, **Then** the system returns only matching content observed from that source within the configured limit.
2. **Given** a source result contains a post/profile identifier, author identity, URL, or timestamp, **When** it is normalized, **Then** those values are copied from the observed source and are not randomly generated or inferred as facts.
3. **Given** a source contains no matching content, **When** the scan completes, **Then** the job succeeds with zero new leads and creates no placeholder or sample lead.
4. **Given** the requested channel is LinkedIn but no LinkedIn scanner is available, **When** the scan starts, **Then** the job fails clearly and does not run a Facebook, Threads, TikTok, or other channel scanner as a fallback.

### User Story 2 - See Evidence and Honest Failure States (Priority: P1)

As a sales operator, I want to inspect where each LinkedIn lead came from and why a scan failed so that I can distinguish verified results from AI enrichment and troubleshoot access problems.

**Why this priority**: Traceability is required to trust a lead and to prevent fabricated results from reaching sales workflows.

**Independent Test**: Run fixture scans for a valid source, a blocked/login-required source, malformed source, and unavailable source; verify evidence is present for valid results and explicit error/skip state is shown for invalid results.

**Acceptance Scenarios**

1. **Given** a LinkedIn lead is persisted, **When** it is opened in the CRM, **Then** the record shows the source URL, external source ID, observed scan time, and channel as LinkedIn.
2. **Given** a source is blocked, requires unavailable authorization, returns a CAPTCHA, or cannot be read, **When** the scan handles it, **Then** the job records an actionable error or skipped-source result and creates no lead for that source.
3. **Given** AI scoring or contact extraction enriches a verified result, **When** the lead is displayed, **Then** generated enrichment is distinguishable from source-observed text and is never used to invent a name, post, URL, or contact value.
4. **Given** an existing LinkedIn demo/seed record is present, **When** the scan results are reviewed, **Then** it is labeled as demo/unverified or excluded from the live scan result set and is never presented as newly observed LinkedIn content.

### User Story 3 - Persist and Deduplicate Verified Leads (Priority: P1)

As a CRM user, I want verified LinkedIn results to use the existing lead pipeline so that scoring, deduplication, filtering, and status management remain consistent without losing source provenance.

**Why this priority**: A trustworthy scan is useful only when its verified output remains trustworthy after persistence and re-scanning.

**Independent Test**: Ingest the same fixture result twice and verify one CRM lead remains with its source identity and provenance intact, while a distinct source result creates a separate lead.

**Acceptance Scenarios**

1. **Given** a verified LinkedIn result contains buying-intent text, **When** it enters the pipeline, **Then** existing scoring may add intent metadata while the observed content remains unchanged.
2. **Given** the same LinkedIn source result is returned again, **When** it is ingested, **Then** deduplication prevents a second lead without replacing the original provenance with generated values.
3. **Given** two results have different stable LinkedIn source IDs, **When** they are ingested, **Then** both may be persisted as separate leads.
4. **Given** a scan partially succeeds and partially fails, **When** the job completes, **Then** successfully verified leads are persisted and the failure is visible as a partial/error outcome rather than hidden.

## Edge Cases

- A LinkedIn page changes or removes its canonical URL between scans.
- A source exposes text but no stable post/profile ID.
- The same post is reached through multiple configured URLs.
- A source returns empty, truncated, localized, or consent-wall content.
- A configured source URL belongs to another platform or a private LinkedIn resource.
- Existing seeded LinkedIn rows are mixed with live rows in the CRM list.
- A keyword matches AI-generated enrichment but not the source-observed text.

## Requirements

### Functional Requirements

- **FR-001**: The system MUST provide a LinkedIn-specific scan path that never falls back to another platform scanner.
- **FR-002**: The scanner MUST accept only LinkedIn sources that the configured access method is authorized to read and MUST reject unsupported, private, or non-LinkedIn sources.
- **FR-003**: Every persisted live LinkedIn lead MUST retain source-observed content, channel identity, source URL, stable external identifier when available, and scan timestamp.
- **FR-004**: The scanner MUST NOT generate or fabricate author names, post/profile IDs, URLs, content, timestamps, phone numbers, or email addresses to fill missing source data.
- **FR-005**: A scan with no matches MUST return zero new leads without inserting sample, placeholder, or cross-channel records.
- **FR-006**: Blocked, login-required, CAPTCHA, rate-limited, malformed, unavailable, and unsupported sources MUST produce an explicit error or skipped-source outcome and MUST NOT produce fabricated leads.
- **FR-007**: AI intent scoring and contact extraction MAY enrich a verified result, but generated values MUST be labeled as enrichment and MUST NOT overwrite or impersonate source facts.
- **FR-008**: The system MUST preserve source provenance through deduplication, persistence, CRM display, and subsequent scans.
- **FR-009**: Existing LinkedIn demo or seed data MUST be clearly separated from live scan results and MUST NOT be counted as newly verified scan output.
- **FR-010**: The scanner MUST enforce a bounded per-job result/request limit and bounded retries so a scan cannot run indefinitely.
- **FR-011**: Partial success MUST be represented explicitly: verified results may be saved, while failed sources remain visible in the job outcome.
- **FR-012**: Automated tests MUST prove that fixture-derived results are source-faithful and that blocked, empty, unsupported, missing-ID, no-fallback, duplicate, and partial-failure cases never create fabricated leads.
- **FR-013**: The feature MUST not perform LinkedIn posting, messaging, connection requests, private-data collection, CAPTCHA bypassing, or access-control circumvention.

## Key Entities

- **LinkedIn Source**: A configured LinkedIn URL or authorized source descriptor with optional keywords and scan limits.
- **Observed LinkedIn Result**: Content and identity fields directly read from an allowed source during one scan, including provenance and retrieval metadata.
- **Live LinkedIn Lead**: A persisted CRM lead whose source fields originate from an observed result and whose AI fields are clearly enrichment.
- **LinkedIn Scan Job**: A bounded execution recording status, counts, timestamps, source-level failures, and whether results were verified, partial, empty, or failed.
- **Demo LinkedIn Record**: Seed or fixture data that must remain visibly separate from live scan output.

## Success Criteria

- **SC-001**: In deterministic fixture tests, 100% of persisted live LinkedIn leads have source URL, channel identity, and source-faithful content; no test result uses generated source identity.
- **SC-002**: In all covered blocked, unauthorized, CAPTCHA, unavailable, malformed, and unsupported-source cases, zero fabricated leads are inserted.
- **SC-003**: A LinkedIn scan with no matching content inserts zero leads and reports a successful empty result rather than sample data.
- **SC-004**: Re-scanning the same fixture result produces no duplicate live LinkedIn lead and preserves the original provenance.
- **SC-005**: A request for LinkedIn never inserts a lead whose channel is Facebook, Threads, TikTok, or another platform.
- **SC-006**: Every partial or failed scan exposes enough source-level error information for an operator to identify the affected source without inspecting server logs.
- **SC-007**: The scan respects its configured limit and bounded retry policy in deterministic tests.

## Assumptions

- The MVP uses only an access path the operator is authorized to use; public sources are preferred, and authenticated access is allowed only when explicitly configured and compliant with platform policy.
- LinkedIn does not provide usable source data merely because a search URL is constructed; synthetic search-result rows are prohibited.
- Missing source fields remain empty or unavailable instead of being filled by model guesses.
- Existing scoring, CRM persistence, and deduplication remain shared infrastructure unless tests show they cannot preserve provenance.
- A later official LinkedIn connector may expand source coverage, but it must preserve the same no-fabrication contract.
