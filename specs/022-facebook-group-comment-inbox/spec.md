# Feature Specification: Facebook Group Comment Scanner Page

**Feature Branch**: `feature/facebook-group-comment-scanner`
**Created**: 2026-09-17
**Status**: Draft
**Input**: "Browser session + Playwright cho Facebook Group, tạo page Facebook dưới section SOCIAL sidebar nav"

## Overview

Add a dedicated `Facebook` page under the dashboard's `SOCIAL` sidebar section. The page lets an authorized user connect or reuse a browser session, configure one Facebook Group, scan visible posts and comments with Playwright, and review verified comments as CRM lead candidates.

The feature must collect only content the connected account can legitimately see. It must preserve real Facebook identifiers and URLs, never generate random post/comment IDs, and fail clearly on login expiry, CAPTCHA, permission changes, blocked pages, or incomplete source data.

## User Scenarios & Testing

### User Story 1 - Open the Facebook Social Page (Priority: P1)

As a marketer, I want a dedicated Facebook page under SOCIAL so that I can configure and monitor Facebook Group comment collection without mixing it with other social channels.

**Why this priority**: The page is the entry point for the requested workflow and gives the user a clear place to connect and scan.

**Independent Test**: Open the dashboard and verify `Facebook` appears under `SOCIAL`; select it and verify the page renders connection state, Group configuration, scan controls, job status, and collected comments.

**Acceptance Scenarios**

1. **Given** the dashboard is loaded, **When** the user views the sidebar, **Then** a `Facebook` navigation item appears directly under `SOCIAL` alongside the existing social pages.
2. **Given** the user selects `Facebook`, **When** the page loads, **Then** it shows browser-session status, Group URL input, keyword input, scan limit, Connect/Check session controls, and recent scan status.
3. **Given** no Facebook session is connected, **When** the page is opened, **Then** it explains that scanning is unavailable until the user completes browser login and does not show fake comments.

### User Story 2 - Scan Comments from an Owned or Authorized Group (Priority: P1)

As a Group owner or authorized moderator, I want to scan comments from one configured Group so that real buying-intent comments can enter the CRM pipeline.

**Why this priority**: This is the core business workflow and must be bounded to a Group the connected account is authorized to view.

**Independent Test**: With a logged-in browser session and a fixture or test Group page, configure one Group URL and keyword, run a scan, and verify only observed matching comments are returned.

**Acceptance Scenarios**

1. **Given** a valid Facebook Group URL, an authenticated browser session, and keywords, **When** the user starts a scan, **Then** Playwright opens that Group and returns only comments observed in the rendered page within the configured limit.
2. **Given** an observed comment contains a configured keyword, **When** it is normalized, **Then** the record retains the real `comment_id`, `post_id`, `author_id` when available, author name, content, timestamp, comment URL, and Group URL.
3. **Given** an observed comment does not match the configured keywords, **When** the scan completes, **Then** it is not inserted as a lead.
4. **Given** the same comment appears in a later scan, **When** it is processed again, **Then** the real `comment_id` prevents a duplicate CRM lead.
5. **Given** the Group contains no matching comments, **When** the scan completes, **Then** the job reports zero new leads without inserting sample or placeholder comments.

### User Story 3 - Handle Session and Access Failures Honestly (Priority: P1)

As an operator, I want clear session and access errors so that I know whether a scan failed because of login, permissions, CAPTCHA, rate limits, or the Group itself.

**Why this priority**: Browser automation is stateful; hiding access failures would make the CRM appear empty or successful when it is not.

**Independent Test**: Run deterministic fixtures for missing session, expired session, login wall, CAPTCHA, unauthorized Group, unavailable Group, malformed comment, and successful partial scan; verify each job outcome.

**Acceptance Scenarios**

1. **Given** no valid Facebook session exists, **When** a scan is requested, **Then** the job fails with login guidance and creates zero leads.
2. **Given** Facebook displays a login wall, CAPTCHA, or permission error, **When** the scanner encounters it, **Then** the job records a specific blocked/access outcome and does not fabricate results.
3. **Given** some posts are readable and another page fails, **When** the scan finishes, **Then** verified comments may persist while the job reports a partial outcome and identifies the failed page.
4. **Given** an extracted comment lacks a stable real comment ID or source URL, **When** it is normalized, **Then** it is skipped and counted in a validation warning rather than persisted with a generated ID.
5. **Given** the user changes or removes the Group URL, **When** a scan is started, **Then** the scanner uses only the currently saved Group and never crawls an old or unrelated source.

### User Story 4 - Review and Promote Verified Comments (Priority: P2)

As a sales operator, I want to review Facebook comments with source evidence and intent enrichment so that I can decide which comments become CRM leads.

**Why this priority**: Collection alone is not enough; sales needs evidence and a controlled handoff to CRM.

**Independent Test**: Review a fixture result and verify the page shows source evidence, observed comment text, AI intent as enrichment, contact fields when observed/extracted, and a link to the original Group post/comment.

**Acceptance Scenarios**

1. **Given** a verified comment is displayed, **When** the operator opens its detail, **Then** the page shows Group URL, post URL, comment URL or source identifier, author, observed text, scan time, and verification status.
2. **Given** AI scoring enriches a verified comment, **When** it is shown, **Then** intent score/reason and extracted contact fields are visibly enrichment and do not replace source facts.
3. **Given** a comment is already a CRM lead, **When** the next scan sees it again, **Then** the page shows its existing status rather than creating a duplicate.

## Edge Cases

- The Group is private and the connected account is not a member.
- The user is a member but lacks permission to view a post or comment.
- Facebook changes DOM selectors or loads comments only after interaction.
- Nested replies are returned without a parent post ID.
- A comment author deletes or edits content between scans.
- The same comment is visible through pagination or multiple posts.
- A scan reaches the configured limit or a bounded timeout.
- Browser session cookies expire during a scan.
- The connected account has multiple Facebook profiles/pages and the wrong profile is active.

## Requirements

### Functional Requirements

- **FR-001**: The dashboard MUST render a `Facebook` navigation item directly under the `SOCIAL` section.
- **FR-002**: The Facebook page MUST expose browser-session status, Group URL configuration, keyword configuration, bounded scan limit, scan action, job status, and collected-comment results.
- **FR-003**: The scanner MUST use the connected browser session and Playwright to read only content visible to that session.
- **FR-004**: The scanner MUST support one configured Facebook Group per scan in the MVP and MUST reject non-Facebook or malformed Group URLs.
- **FR-005**: Every persisted live comment lead MUST retain real source identifiers when available, including `comment_id`, `post_id`, `author_id`, Group URL, post/comment URL, observed content, and observed timestamp.
- **FR-006**: The scanner MUST never generate random or fabricated comment IDs, post IDs, author IDs, names, URLs, timestamps, comments, or contact values.
- **FR-007**: A comment without sufficient stable source identity or source evidence MUST be skipped and reported, not persisted as a lead.
- **FR-008**: The worker MUST deduplicate by real Facebook comment identity and preserve provenance across rescans.
- **FR-009**: The scanner MUST enforce bounded comments, pages, retries, concurrency, and timeout limits.
- **FR-010**: Login walls, expired sessions, CAPTCHA, permission errors, rate limits, selector failures, and unavailable Groups MUST produce explicit job outcomes and MUST NOT be reported as successful empty scans.
- **FR-011**: Partial success MUST preserve verified comments while exposing source-level failures and validation skips.
- **FR-012**: AI intent/contact extraction MAY enrich verified comments but MUST remain distinguishable from observed Facebook facts.
- **FR-013**: The page MUST provide a source-evidence detail view and an original-source link where Facebook exposes one.
- **FR-014**: The feature MUST not bypass CAPTCHA, access private content without authorization, automate posting/commenting/messaging, or evade Facebook security controls.
- **FR-015**: Automated tests MUST cover navigation, session states, URL validation, real-ID extraction, keyword filtering, deduplication, bounded limits, partial failures, and no-fabrication behavior without requiring a live Facebook account.

## Key Entities

- **Facebook Browser Session**: A persistent authenticated browser profile whose visible permissions determine what can be scanned.
- **Facebook Group Source**: One configured Group URL and its validated Group identity.
- **Observed Facebook Comment**: A rendered comment with source evidence and real platform identifiers.
- **Facebook Scan Job**: A bounded execution recording session state, Group, status, counts, validation skips, and source-level failures.
- **Facebook Comment Lead**: A CRM lead derived from an observed comment, with source facts separated from AI enrichment.

## Success Criteria

- **SC-001**: `Facebook` is visible under `SOCIAL` and opens a dedicated page in one click.
- **SC-002**: 100% of fixture-persisted Facebook comments retain a real source ID and source URL; no generated platform identifiers are accepted.
- **SC-003**: Re-scanning the same fixture comment creates zero duplicates.
- **SC-004**: Missing session, login wall, CAPTCHA, permission, malformed-source, and timeout fixtures create zero fabricated leads and expose a non-success outcome.
- **SC-005**: A bounded fixture scan respects configured page/comment limits and completes within the deterministic test timeout.
- **SC-006**: Partial scans preserve valid comments and report every failed/ skipped source condition.

## Assumptions

- The MVP targets a Group the operator owns or is authorized to access.
- Browser session setup/login is performed by the user; credentials and cookies are never stored in source code or sent to the model.
- The current Facebook scanner's random ID fallback is not reused; this feature introduces a real-ID extraction contract.
- Graph API integration is out of scope for the MVP unless Meta grants the required Group permissions.
- The existing CRM lead scoring and storage pipeline is reused after source validation.

## Verbatim Constraints

- `Facebook`
- `SOCIAL`
- `comment_id`
- `post_id`
- `author_id`
- `Facebook Group`
- `Playwright`
