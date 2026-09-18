# Feature Specification: TikTok Lead Scanner

**Feature Branch**: `018-tiktok-lead-scanner`
**Created**: 2026-09-17
**Status**: Draft
**Input**: User request: "#crm/scan đã có chức năng scan Facebook. Còn lại LinkedIn và TikTok cái nào implement nhanh hơn thì lên spec cho cái đó"

## Decision

TikTok is selected over LinkedIn because the repository already contains a
`TikTokScanner`, a worker registry entry, seeded channel configuration, UI
channel controls, and scanner tests. The current TikTok adapter returns sample
leads; this feature replaces that placeholder behavior with a real, bounded
scan while preserving the existing `BaseSocialScanner` and lead-ingestion
pipeline.

## User Scenarios & Testing

### User Story 1 - Scan TikTok Sources (Priority: P1)

As a marketer, I want to scan configured TikTok video sources for buying-intent
content so that verified TikTok leads enter the same CRM pipeline as Facebook
leads.

**Independent Test**: Configure a public TikTok video URL and one keyword, run a
TikTok scan, and verify that matching video content is returned as a normalized
lead with a source URL matching the configured video ID.

**Acceptance Scenarios**:

1. **Given** a TikTok channel has public video URLs and keywords, **When** the
   user clicks scan, **Then** the worker scans only those configured sources
   within the requested limit.
2. **Given** a public TikTok video contains a configured keyword, **When** the
  scan completes, **Then** it is returned as a `RawLead` with channel `tiktok`,
  the verified video URL, content, author when available, and external ID.
3. **Given** a source is unavailable, blocked, or requires login, **When** the
   scan runs, **Then** the job records a useful error and does not fabricate
   leads for that source.
4. **Given** a scan is already running for the same channel, **When** another
   scan is requested, **Then** the system does not start an unbounded duplicate
   crawl.

### User Story 2 - Score and Persist TikTok Leads (Priority: P1)

As a sales operator, I want TikTok results to use the existing lead scoring and
storage pipeline so that I can review them alongside leads from other channels.

**Independent Test**: Run a scan against fixture results containing phone,
email, and buying-intent language, then verify contact extraction, intent score,
deduplication, and persistence in the existing CRM lead list.

**Acceptance Scenarios**:

1. **Given** a TikTok result contains a phone number or email, **When** it is
   ingested, **Then** the existing contact extraction stores the normalized
   contact fields.
2. **Given** a TikTok result expresses buying intent, **When** it is ingested,
   **Then** the existing intent scorer assigns score and level using the same
   contract as Facebook.
3. **Given** the same TikTok result is seen in a later scan, **When** it is
   ingested, **Then** the existing deduplication rules prevent a duplicate lead.
4. **Given** a scan returns no matching results, **When** the job completes,
   **Then** the UI reports zero new leads and preserves the successful job
   status.

### User Story 3 - Configure and Review TikTok Scans (Priority: P2)

As a marketer, I want to configure TikTok keywords and public source URLs and
review the resulting leads so that I can tune the scan without code changes.

**Independent Test**: Edit TikTok keywords and source URLs in the existing
channel configuration UI, run a scan, and verify the saved configuration is
used and the lead list is filterable by TikTok.

**Acceptance Scenarios**:

1. **Given** the user edits TikTok keywords or source URLs, **When** they save
   the channel configuration, **Then** the next scan uses the new values.
2. **Given** TikTok leads exist, **When** the user opens the TikTok lead list,
   **Then** each row shows author, content, source link, contact fields, intent,
   and scan time.
3. **Given** a user lacks the existing CRM scan permission, **When** they try to
   start or configure a TikTok scan, **Then** the request is denied consistently
   with other social channels.

## Functional Requirements

- **FR-001**: The system MUST replace the TikTok sample-data scanner with a real,
  bounded scan of configured public TikTok video URLs.
- **FR-002**: The scanner MUST preserve the existing `BaseSocialScanner` and
  `RawLead` contract and return `channel_id="tiktok"`.
- **FR-003**: The scanner MUST support keyword matching against verified public
  video title/description content before results enter the lead pipeline.
- **FR-004**: Each returned lead MUST include a stable video identifier, author
  identity when available, content snippet, and a source URL whose video ID
  matches the configured source.
- **FR-005**: The worker MUST continue using the existing contact extraction,
  intent scoring, persistence, and deduplication behavior.
- **FR-006**: The scanner MUST enforce a per-job result/request limit and bounded
  retries so a public source cannot create an unbounded crawl.
- **FR-007**: Source failures, login walls, CAPTCHA challenges, and rate limits
  MUST produce an explicit scan error or skipped-source result and MUST NOT
  produce fabricated fallback leads.
- **FR-008**: The existing TikTok channel configuration UI MUST remain usable for
  editing keywords and source URLs.
- **FR-009**: The existing scan job status MUST expose TikTok success, zero-result,
  partial-failure, and failure outcomes.
- **FR-010**: The feature MUST not require TikTok write permissions, posting,
  messaging, account automation, or collection of private content.
- **FR-011**: Tests MUST cover normalization, keyword filtering, source failure,
  deduplication, scoring integration, and worker persistence without network
  access.

## Key Entities

- **TikTok Source**: A configured public TikTok video URL plus optional keyword
  filters. Profile, search, and hashtag URLs are rejected in the MVP.
- **TikTok Raw Result**: Verified public video metadata normalized into `RawLead`.
- **TikTok Scan Job**: One bounded worker execution with status, timestamps,
  result count, and error details.
- **Social Lead**: Existing persisted CRM lead enriched by scoring and contact
  extraction.

## Success Criteria

- **SC-001**: A marketer can configure a TikTok source and start a scan from the
  existing CRM scan page without code changes.
- **SC-002**: A fixture-based scan returns only keyword-matching TikTok results
  and maps every returned result to a valid `RawLead`.
- **SC-003**: Re-running the same fixture scan creates zero duplicate CRM leads.
- **SC-004**: At least 95% of normal fixture results containing contact details
  retain the correct phone/email fields after ingestion.
- **SC-005**: Every blocked, unavailable, or login-required source is visible as
  an error or skipped outcome rather than silently reported as success.
- **SC-006**: A scan respects its configured limit and completes within a bounded
  test timeout without network access in deterministic tests.

## Assumptions and Scope

- The first release uses publicly accessible TikTok video pages and does not
  automate a logged-in TikTok account.
- The existing social channel configuration, scan worker, CRM tables, scorer,
  and permissions are reused.
- TikTok result shapes may vary; missing author or timestamp fields are allowed
  and must be represented honestly.
- Network integration tests, if added later, are opt-in and never required by
  the deterministic release gate.

## Out of Scope

- LinkedIn scanning. It should be specified separately after a connector and
  authentication decision exists.
- TikTok profile/search/hashtag crawling and comment extraction. These require
  a separate extraction contract and must not be inferred from page metadata.
- TikTok login, private videos, direct messages, posting, commenting, liking,
  following, or account changes.
- Proxy rotation or CAPTCHA bypassing.
- A new CRM lead model or a second scoring pipeline.