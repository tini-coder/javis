# Feature Specification: Threads Real Lead Scanner

**Feature Branch**: `029-threads-real-lead-scanner`
**Created**: 2026-09-20
**Status**: Draft
**Input**: User request: "lên spec quét threads trên page #crm/scan . quan trọng là tính chính xác của scan"

## Overview

Add a trustworthy Threads scanning path to the existing CRM Social Scan page. The scanner must replace the current sample-data behavior with results observed from an authorized Threads access path. Every live Threads lead must preserve source evidence and stable identity, while unavailable, blocked, malformed, or unauthorized access must produce an explicit non-success outcome instead of fabricated leads.

Accuracy is the primary product requirement: the system must prefer zero results or a visible error over plausible-looking names, contact details, IDs, URLs, timestamps, or post text that were not observed from Threads.

## User Scenarios & Testing

### User Story 1 - Scan Authorized Threads Sources (Priority: P1)

As a sales operator, I want to scan configured Threads keywords or authorized source URLs from `#crm/scan` so that the CRM receives current, source-faithful Threads leads.

**Why this priority**: The scanner is valuable only when every result is a real Threads observation rather than sample or generated data.

**Independent Test**: Run a deterministic fixture scan through the Threads scanner with a valid observed result and verify the returned lead contains only fixture-provided identity, content, URL, timestamp, and matched keyword fields.

**Acceptance Scenarios**:

1. **Given** a configured keyword and an authorized Threads search/source provider, **When** the operator starts a scan, **Then** the worker returns only matching Threads records observed from that provider within the configured limit.
2. **Given** an authorized Threads source URL, **When** the source is scanned, **Then** the result retains the observed post ID, author identity, post URL, text, and timestamp when available.
3. **Given** no matching Threads content is returned, **When** the scan completes, **Then** it reports a successful empty result and creates no placeholder or sample lead.
4. **Given** multiple keywords or overlapping sources, **When** the scan runs, **Then** results are bounded and repeated source identities are deduplicated.

### User Story 2 - Preserve Source Evidence and Separate Enrichment (Priority: P1)

As a CRM user, I want to verify where a Threads lead came from so that AI intent scoring and extracted contact details do not get confused with observed Threads facts.

**Why this priority**: Provenance prevents fabricated or misattributed leads from entering sales workflows.

**Independent Test**: Ingest a fixture result and verify the persisted CRM record retains the source URL, stable external ID, observed author/text/timestamp, retrieval metadata, and channel identity; verify AI fields are enrichment only.

**Acceptance Scenarios**:

1. **Given** a Threads result with a stable post ID and source URL, **When** it is normalized, **Then** those exact values are persisted and the result is marked source-verified.
2. **Given** a result contains a phone number or email in its observed text, **When** it is persisted, **Then** the observed content is retained and extracted contact values remain traceable as enrichment.
3. **Given** a result lacks a stable source identity, source URL, or sufficient observed text, **When** it is normalized, **Then** it is skipped and reported rather than assigned a generated value.
4. **Given** the same Threads post is returned on a later scan, **When** it is ingested, **Then** the existing channel and source identity prevent a duplicate without replacing provenance.

### User Story 3 - Report Access and Data-Quality Failures Honestly (Priority: P1)

As an operator, I want explicit scan outcomes when Threads access is unavailable or data is incomplete so that an empty CRM never looks like a successful scan when the source could not be checked.

**Why this priority**: Threads search and browser access can change, require login, hit rate limits, or return incomplete markup; hiding those failures makes scan accuracy impossible to assess.

**Independent Test**: Run deterministic fixtures for missing connector, login wall, CAPTCHA, rate limit, timeout, malformed result, empty result, valid result, and partial result; verify job status, error details, and zero-fabrication behavior.

**Acceptance Scenarios**:

1. **Given** no approved Threads connector or authorized access path is available, **When** a scan starts, **Then** the job fails with setup guidance and inserts zero leads.
2. **Given** Threads returns a login wall, CAPTCHA, permission error, rate limit, timeout, or changed response shape, **When** the scanner handles it, **Then** the job exposes an actionable error or skipped-source state and does not fabricate leads.
3. **Given** some source records are valid and others are malformed or unavailable, **When** the scan completes, **Then** valid verified records may persist while invalid records and source failures are reported as a partial outcome.
4. **Given** the requested channel is Threads, **When** its connector is unavailable, **Then** the worker fails closed and never runs Facebook, LinkedIn, TikTok, or generated sample data as fallback.

### User Story 4 - Review Verified Threads Leads in CRM (Priority: P2)

As a sales operator, I want Threads leads to remain identifiable in the existing CRM workflow so that I can inspect the original source before contacting someone.

**Why this priority**: Source-faithful records must remain trustworthy after they enter the shared CRM pipeline.

**Independent Test**: Complete a fixture-backed scan and verify the resulting CRM row shows Threads channel, source link, observed content, scan time, and distinct enrichment fields.

**Acceptance Scenarios**:

1. **Given** a verified Threads lead is persisted, **When** it appears in `#crm/leads`, **Then** it is labeled Threads and exposes the original source URL when available.
2. **Given** AI scoring adds intent or contact enrichment, **When** the lead is opened, **Then** observed source fields and generated enrichment remain distinguishable.
3. **Given** a scan job is partial or failed, **When** the operator reviews the job history, **Then** the outcome does not claim a complete successful Threads scan.

## Edge Cases

- The Threads provider requires login or the session expires during a scan.
- Threads presents a CAPTCHA, rate limit, consent wall, or unsupported response shape.
- A result contains text but no stable post ID or canonical URL.
- A result contains an author name but no author ID; missing identity remains empty unless the source provides it.
- The same post is returned through multiple keywords or source URLs.
- A post is deleted or edited between scans.
- The source returns localized content, truncated text, reposts, replies, or unsupported private content.
- The configured keyword list is empty, duplicated, whitespace-only, or contains Vietnamese diacritics.
- Existing seeded/demo Threads records are present alongside live scan output.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The `#crm/scan` page MUST expose a Threads scan configuration using the existing social-channel workflow.
- **FR-002**: The Threads scanner MUST use only an authorized, explicitly configured access path and MUST reject unsupported or private sources.
- **FR-003**: Every persisted live Threads lead MUST retain the source-observed channel identity, content, source URL when available, stable external post ID when available, author identity when available, observed timestamp when available, and retrieval timestamp.
- **FR-004**: The scanner MUST NOT generate or fabricate post IDs, author IDs, names, URLs, text, timestamps, phone numbers, or email addresses to fill missing source data.
- **FR-005**: A result without sufficient stable source identity or source evidence MUST be skipped and reported, not persisted as a lead.
- **FR-006**: The scanner MUST apply configured keyword matching to source-observed text and MUST not match only against AI-generated enrichment.
- **FR-007**: The worker MUST enforce bounded result counts, pagination, retries, concurrency, and timeout behavior for each Threads scan.
- **FR-008**: The worker MUST deduplicate repeated Threads results by stable source identity and channel, including duplicates returned for multiple keywords or sources.
- **FR-009**: Empty, blocked, unauthorized, CAPTCHA, rate-limited, timed-out, malformed, and unavailable source states MUST produce explicit scan outcomes and MUST NOT be reported as successful empty scans.
- **FR-010**: Partial success MUST preserve valid verified leads while exposing invalid-record skips and source-level failures.
- **FR-011**: AI intent scoring and contact extraction MAY enrich a verified Threads lead, but generated values MUST remain distinguishable from source-observed fields and MUST NOT overwrite source facts.
- **FR-012**: Existing Threads demo or seed records MUST be distinguishable from live scan output and MUST NOT be counted as newly verified results.
- **FR-013**: The worker MUST fail closed for Threads connector failure and MUST NOT fall back to another platform scanner or generated sample data.
- **FR-014**: The CRM record MUST retain an original-source link or stable source reference for every result where Threads provides one.
- **FR-015**: The feature MUST not perform Threads posting, messaging, following, liking, private-content access, CAPTCHA bypass, or access-control circumvention.
- **FR-016**: Automated tests MUST cover source-faithful normalization, keyword filtering, empty results, missing identity, duplicate results, bounded limits, connector/access failures, partial success, worker persistence, and no-fallback behavior without requiring live Threads access.

## Key Entities

- **Threads Access Path**: An authorized provider, browser session, or configured source descriptor used to observe Threads content.
- **Threads Scan Query**: Configured keywords, optional source URLs, result limit, retrieval time, and access/provider context.
- **Observed Threads Result**: A source-returned post or reply with real content, identity, URL, timestamp, stable ID, and provenance.
- **Threads Scan Job**: A bounded execution recording status, counts, validation skips, timestamps, provider/access state, and source-level errors.
- **Live Threads Lead**: A CRM lead whose source fields originate from an observed Threads result and whose AI fields are enrichment.
- **Threads Demo Record**: Seeded or fixture data that is not counted as live verified scan output.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In deterministic fixture tests, 100% of persisted live Threads leads retain source-faithful content, channel identity, and stable source identity or an explicitly documented source-reference fallback.
- **SC-002**: In all covered missing-access, login-wall, CAPTCHA, rate-limit, timeout, malformed, unsupported, and empty-source cases, zero fabricated Threads leads are inserted.
- **SC-003**: Re-scanning the same fixture result through one or multiple keywords creates zero duplicate live Threads leads and preserves original provenance.
- **SC-004**: Every partial or failed Threads scan exposes a non-success status and enough source-level error information for an operator to identify the problem without inspecting server logs.
- **SC-005**: Every covered scan respects its configured result, pagination, retry, and timeout bounds.
- **SC-006**: In fixture tests, keyword matching never accepts a result whose source-observed text does not contain a configured keyword.
- **SC-007**: A verified Threads lead can be opened from CRM with its original source link or stable source reference and with observed fields distinguishable from AI enrichment.

## Assumptions

- The MVP uses only a Threads access method the operator is authorized to use; public access is preferred, and authenticated access is allowed only when explicitly configured and compliant with platform rules.
- The current `ThreadsScanner` sample templates are not acceptable production behavior and will be replaced or disabled by the implementation.
- Missing source fields remain empty or unavailable rather than being filled by model guesses.
- Existing worker, CRM persistence, deduplication, scoring, permissions, and scan-job storage are reused where they preserve the accuracy contract.
- Network integration tests are optional and must never be required by the deterministic release gate.
- If no compliant Threads connector is available, the feature reports unavailable rather than switching to synthetic data or another platform.

## Out of Scope

- Threads posting, replying, liking, following, messaging, or account automation.
- CAPTCHA bypass, login-wall bypass, private-content collection, or access-control circumvention.
- Claims of market-wide completeness or real-time coverage beyond the configured source/provider.
- Replacing the shared CRM lead-management workflow.
