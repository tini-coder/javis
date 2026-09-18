# Feature Specification: TikTok Keyword Search Provider

**Feature Branch**: `feature/tiktok-keyword-search`
**Created**: 2026-09-17
**Status**: Draft
**Input**: "Bỏ field URL nguồn TikTok, nhập keyword và quét kết quả TikTok thật"

## Overview

Allow the TikTok scanner to search by keyword without requiring users to enter video URLs. Results must come from an authorized TikTok search provider and retain source evidence. If the provider is unavailable, unapproved, expired, rate-limited, or returns data outside the contract, the scan must fail clearly and create no fabricated leads.

The preferred provider is TikTok Research API video query. It requires an approved Research Tools project, client credentials, access-token handling, and compliance with TikTok eligibility and data-use rules. The feature must not silently replace it with HTML scraping, generated examples, or an unverified third-party result source.

## User Scenarios & Testing

### User Story 1 - Search TikTok by Keyword (Priority: P1)

As a marketer, I want to configure keywords such as `tư vấn phần mềm` and scan TikTok without entering individual video URLs so that relevant public videos can enter the CRM through a repeatable search workflow.

**Why this priority**: Removing manual source URLs is the requested workflow improvement, but it is valuable only when search results are real and traceable.

**Independent Test**: With an approved provider fixture, configure one keyword, run a bounded scan, and verify returned records map to real TikTok video IDs, descriptions, authors, timestamps, and source URLs.

**Acceptance Scenarios**

1. **Given** a configured keyword and an authorized TikTok search provider, **When** the user starts a scan, **Then** the worker queries the provider and returns only source-observed video records within the configured limit.
2. **Given** the provider returns no matching videos, **When** the scan completes, **Then** the job reports an empty successful result and inserts no placeholder lead.
3. **Given** a user leaves the old source URL field empty, **When** the user saves TikTok configuration, **Then** the configuration is valid and the next scan uses keywords only.
4. **Given** multiple keywords are configured, **When** the scan runs, **Then** the worker applies the existing bounded limit across the combined result set and deduplicates repeated video IDs.

### User Story 2 - Preserve Real TikTok Evidence (Priority: P1)

As a CRM user, I want every TikTok lead to show where it came from so that I can verify it before contacting the author.

**Why this priority**: A keyword search without evidence would create the same trust problem as fabricated sample data.

**Independent Test**: Ingest a fixture response and verify the CRM record preserves video ID, canonical URL, description, author, create time, provider, query keyword, and retrieval time.

**Acceptance Scenarios**

1. **Given** a provider result contains a stable video ID and canonical URL, **When** it is normalized, **Then** the persisted lead uses those source values and marks the source verified.
2. **Given** a provider result lacks a stable video ID, canonical URL, or source description, **When** it is normalized, **Then** the result is skipped with a reason and no lead is created.
3. **Given** AI scoring extracts contacts or intent, **When** the lead is saved, **Then** enrichment remains distinct from source-observed TikTok fields.
4. **Given** a video is returned again for a later keyword scan, **When** it is ingested, **Then** the existing channel/video identity prevents a duplicate lead.

### User Story 3 - Honest Provider and Compliance States (Priority: P1)

As an operator, I want setup, eligibility, token, quota, and provider failures to be explicit so that an empty CRM never looks like a successful scan when access was unavailable.

**Why this priority**: TikTok Research API access is approval-gated and its data may be delayed; hiding those constraints would make the feature misleading.

**Independent Test**: Run fixtures for missing credentials, unapproved scope, expired token, rate limit, provider outage, delayed/empty response, and valid response; verify each outcome and persistence behavior.

**Acceptance Scenarios**

1. **Given** no approved TikTok provider credentials are configured, **When** a scan starts, **Then** the job fails with setup guidance and inserts zero leads.
2. **Given** TikTok returns an unauthorized/scope/quota error, **When** the scan runs, **Then** the job exposes the provider error and does not fall back to HTML scraping or sample data.
3. **Given** TikTok returns archived data that may be delayed, **When** results are displayed, **Then** the UI identifies the retrieval/provider context and does not claim real-time coverage.
4. **Given** the provider returns a partial page or malformed record, **When** the worker processes it, **Then** valid verified records may persist while invalid records are skipped and reported.

## Edge Cases

- Research API application is not approved or the account is not eligible.
- Access token expires during pagination.
- API returns archived results later than the operator expects.
- Keyword is empty, whitespace-only, duplicated, or contains Vietnamese diacritics.
- The same video matches multiple configured keywords.
- Provider returns a video ID but no share URL or description.
- API quota/rate limit is reached part-way through a scan.
- Existing URL-sourced TikTok leads coexist with API-sourced leads.

## Requirements

### Functional Requirements

- **FR-001**: The TikTok configuration MUST support keyword-only scans without requiring video source URLs.
- **FR-002**: The scanner MUST use an authorized, explicitly configured TikTok search provider for keyword scans.
- **FR-003**: The scanner MUST NOT fall back to HTML scraping, generated sample data, random identifiers, or another platform when the provider is unavailable.
- **FR-004**: Each persisted keyword-search lead MUST retain the source video ID, canonical/share URL when provided, source description, author/username when provided, source create time when provided, query keyword, provider name, and retrieval time.
- **FR-005**: A result missing the stable source identity or enough source content to verify it MUST be skipped and reported, not persisted as a lead.
- **FR-006**: The worker MUST enforce a bounded result count, pagination limit, timeout, and retry policy.
- **FR-007**: The worker MUST deduplicate keyword-search results by TikTok video ID and channel, including matches returned for multiple keywords.
- **FR-008**: Provider authentication, approval/scope, quota, outage, malformed-response, and partial-result states MUST be exposed in scan-job status and error details.
- **FR-009**: AI scoring/contact extraction MAY enrich verified results but MUST NOT overwrite or impersonate source-observed values.
- **FR-010**: The UI MUST remove the TikTok video URL source field and explain that results may be delayed according to the provider's data model.
- **FR-011**: The feature MUST not perform TikTok posting, messaging, liking, following, CAPTCHA bypass, private-content access, or access-control circumvention.
- **FR-012**: Automated tests MUST cover valid normalization, empty results, duplicate IDs, missing identity, token/scope/quota errors, pagination bounds, and no-fallback behavior without network access.

## Key Entities

- **TikTok Search Provider**: An approved and configured provider capable of querying public TikTok video data by keyword.
- **TikTok Search Query**: Keyword set, date/region filters if supported, result limit, pagination cursor, and provider retrieval context.
- **Observed TikTok Video**: Provider-returned video data with stable ID and source metadata.
- **Live TikTok Lead**: Existing CRM lead whose source fields originate from an observed video result and whose AI fields are enrichment.
- **TikTok Scan Job**: Bounded execution with provider, query, status, counts, cursors, errors, and data freshness context.

## Success Criteria

- **SC-001**: A user can save TikTok keywords and start a scan without entering any video URL.
- **SC-002**: In fixture tests, 100% of persisted keyword-search leads retain a provider-returned video ID and source evidence.
- **SC-003**: Missing credentials, unauthorized scope, provider outage, malformed data, and quota failures insert zero fabricated leads in all covered cases.
- **SC-004**: Repeated or multi-keyword matches for one video create at most one CRM lead.
- **SC-005**: The configured result and pagination limits are respected in deterministic tests.
- **SC-006**: The UI communicates provider data freshness and does not claim that archived Research API data is real-time.

## Assumptions

- TikTok Research API approval and eligibility are external prerequisites, not guaranteed by this repository.
- Provider credentials are supplied through environment/configuration and never committed or exposed in UI logs.
- If the operator is not eligible for Research API access, the feature remains unavailable rather than switching to an unverified scraper.
- Existing URL-based fixture tests remain supported during migration, but the product UI's TikTok workflow becomes keyword-only after the provider is available.
