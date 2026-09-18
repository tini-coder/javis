# Feature Specification: YouTube Comment Intelligence

**Feature Branch**: `015-youtube-comment-intelligence`
**Created**: 2026-09-16
**Status**: Draft
**Input**: User request: "Tôi có kênh YouTube. cần lấy all comments trên kênh của tôi để phân tích"

## User Scenarios & Testing

### User Story 1 - Sync All Channel Comments (Priority: P1)

As a channel owner, I want Tini to fetch comments from every video on my connected YouTube channel so that no audience feedback is missed during analysis.

**Independent Test**: Connect a YouTube account, run a comment sync, and verify that comments from multiple videos and paginated API responses are stored locally with their video and author metadata.

**Acceptance Scenarios**:

1. **Given** YouTube OAuth is connected and identifies a channel, **When** the user starts a full sync, **Then** Tini discovers the channel's videos and fetches comment threads for every accessible video.
2. **Given** a response contains `nextPageToken`, **When** sync continues, **Then** Tini fetches every subsequent page until no token remains.
3. **Given** a comment thread contains replies, **When** sync runs, **Then** top-level comments and available replies are stored and linked to the same thread.
4. **Given** a comment is already stored, **When** a later sync sees the same YouTube comment ID, **Then** Tini updates its current text/metadata without creating a duplicate.
5. **Given** a video has comments disabled or the API reports an inaccessible video, **When** sync runs, **Then** that video is recorded as skipped/failed and other videos continue syncing.

### User Story 2 - Review and Search Comments (Priority: P1)

As a channel owner, I want to search and review synchronized comments with video, author, date, and engagement context so that I can understand what viewers are saying.

**Independent Test**: Search for a distinctive phrase and verify matching comments show the original text, video title, author, published time, like count, and reply relationship.

**Acceptance Scenarios**:

1. **Given** comments have been synced, **When** the user searches by phrase or author, **Then** matching comments are returned with source video context.
2. **Given** no comments match, **When** search completes, **Then** the UI shows an empty state and the last sync status remains visible.
3. **Given** a comment was edited or deleted on YouTube, **When** the next sync runs, **Then** local status reflects the latest API state without breaking historical sync records.

### User Story 3 - Analyze Comment Themes (Priority: P1)

As a channel owner, I want Tini to analyze synchronized comments so that I can identify recurring questions, sentiment signals, feature requests, and content opportunities.

**Independent Test**: Run analysis on a seeded comment set and verify that the result includes grouped themes, representative comments, counts, and a clear distinction between observed comments and model-generated interpretation.

**Acceptance Scenarios**:

1. **Given** a synchronized comment set, **When** analysis runs, **Then** the result identifies recurring topics and representative evidence comments.
2. **Given** comments contain multiple languages or noisy text, **When** analysis runs, **Then** the original text is preserved and the result does not silently discard unclassified comments.
3. **Given** analysis fails or the model is unavailable, **When** the user requests analysis, **Then** synchronized comments remain available and the failure is shown separately.
4. **Given** new comments arrive after a prior analysis, **When** the user runs analysis again, **Then** the result identifies its sync/analysis cutoff and does not claim coverage beyond that cutoff.

## Functional Requirements

- **FR-001**: The app MUST use the connected YouTube account and configured channel ID, or discover the authenticated account's channel when no ID is configured.
- **FR-002**: The app MUST enumerate all accessible videos in the channel using pagination.
- **FR-003**: The app MUST fetch all accessible comment threads and pages for each video using YouTube Data API pagination.
- **FR-004**: The app MUST store stable YouTube IDs for channels, videos, threads, comments, and replies and enforce idempotent upserts.
- **FR-005**: The app MUST preserve comment text, author display name/channel ID when available, published/updated timestamps, like count, video context, parent thread ID, and reply relationship.
- **FR-006**: The app MUST record sync runs, per-video outcomes, counts, skipped items, and failure reasons.
- **FR-007**: The app MUST continue syncing other videos when one video is unavailable, comments are disabled, or one page fails.
- **FR-008**: The app MUST provide comment search scoped to the authorized user's synchronized channel data.
- **FR-009**: The app MUST expose sync freshness, coverage, and cutoff timestamps in the review and analysis surfaces.
- **FR-010**: The app MUST keep original comments distinct from generated summaries, themes, sentiment, or recommendations.
- **FR-011**: The app MUST avoid exposing synchronized comments to users without permission to access the YouTube/comment analysis area.
- **FR-012**: The app MUST use the existing YouTube read-only OAuth capability and MUST NOT request write permissions for videos or comments.
- **FR-013**: The app MUST respect YouTube API quota limits by using bounded page sizes, resumable sync state, and no unnecessary refetch of unchanged data where the API permits.

## Key Entities

- **YouTube Channel**: Connected channel identity and sync configuration.
- **YouTube Video**: Channel video identity, title, publication time, and comment availability.
- **Comment Thread**: A top-level comment and its reply collection.
- **Comment**: Original user-authored text and metadata, including parent relationship.
- **Comment Sync Run**: Start/end time, cutoff, counts, per-video outcomes, and errors.
- **Comment Analysis Run**: Input sync cutoff, method/model metadata, grouped findings, evidence references, and failure state.

## Success Criteria

- **SC-001**: A full sync reaches every accessible paginated video and comment page without duplicate local comments.
- **SC-002**: At least 95% of accessible video comment data is synchronized in a normal quota-available run; skipped videos have visible reasons.
- **SC-003**: A known comment can be found by phrase in under 10 seconds after sync completes.
- **SC-004**: Every analysis finding links back to one or more original comments and source videos.
- **SC-005**: A failed analysis never removes or corrupts synchronized comments.
- **SC-006**: The UI clearly shows the last successful sync cutoff and incomplete/failed coverage.

## Assumptions and Scope

- The connected OAuth identity owns or can read the target channel.
- “All comments” means all accessible top-level comments and available replies across all accessible channel videos.
- Initial storage is local SQLite in `.tini/state.db`; comments are not automatically posted, edited, or deleted.
- Initial analysis reuses the existing agent/provider layer and remains explicitly user-triggered.

## Out of Scope

- Posting, editing, deleting, moderating, or replying to YouTube comments.
- Scraping comments from channels the user does not control or cannot authorize.
- Automatic public sharing of comment data or analysis.
- Real-time webhooks; sync is user-triggered or scheduled through a later task.
