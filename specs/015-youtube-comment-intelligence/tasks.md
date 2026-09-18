# Tasks: YouTube Comment Intelligence

**Prerequisites**: [spec.md](spec.md), [plan.md](plan.md)

## Phase 1: Foundation

- [ ] T001 Add SQLite schema, unique indexes, and additive migration handling for YouTube channels, videos, threads, comments, sync runs, video outcomes, and analysis runs in `tini/db.py`.
- [ ] T002 [P] Define comment entities, sync status constants, and analysis result contracts in `tini/memory/youtube_comments/models.py`.
- [ ] T003 [P] Add a replaceable SQLite store for idempotent video/comment upserts and scoped search in `tini/memory/youtube_comments/store.py`.
- [ ] T004 Add deterministic fixtures and fake YouTube API services for paginated videos, threads, replies, and partial failures in `evals/deterministic/test_youtube_comments.py`.

## Phase 2: User Story 1 - Sync All Channel Comments

- [ ] T005 [P] [US1] Implement paginated channel video enumeration and comment-thread/reply fetching in `tini/tools/youtube.py`.
- [ ] T006 [US1] Implement resumable sync runs, per-video outcomes, quota/error isolation, and idempotent upserts in `tini/memory/youtube_comments/sync.py`.
- [ ] T007 [US1] Add permission-guarded sync/status endpoints in `tini/ops/dashboard.py`.
- [ ] T008 [US1] Add sync coverage and last-run status UI in `tini/ops/static/js/views.js`.
- [ ] T009 [US1] Add pagination, reply, duplicate, partial failure, and cutoff tests in `evals/deterministic/test_youtube_comments.py`.

## Phase 3: User Story 2 - Review and Search Comments

- [ ] T010 [P] [US2] Implement phrase/author/video scoped search with bounded pagination in `tini/memory/youtube_comments/search.py`.
- [ ] T011 [US2] Add permission-guarded search and comment detail endpoints in `tini/ops/dashboard.py`.
- [ ] T012 [US2] Render search results, video/author/date context, reply relationships, empty state, and sync freshness in `tini/ops/static/js/views.js`.
- [ ] T013 [US2] Add search scope, no-match, permission, and provenance tests in `evals/deterministic/test_youtube_comments.py`.

## Phase 4: User Story 3 - Analyze Comment Themes

- [ ] T014 [P] [US3] Define analysis input/output persistence with sync cutoff and evidence comment IDs in `tini/memory/youtube_comments/analysis.py`.
- [ ] T015 [US3] Integrate explicit comment analysis with the existing provider/agent layer and fail-soft result handling in `tini/memory/youtube_comments/analysis.py`.
- [ ] T016 [US3] Add permission-guarded analysis start/result endpoints in `tini/ops/dashboard.py`.
- [ ] T017 [US3] Render themes, counts, representative comments, source videos, cutoff, and failure state in `tini/ops/static/js/views.js`.
- [ ] T018 [US3] Add deterministic analysis evidence, multilingual/noise, cutoff, and failure-isolation tests in `evals/deterministic/test_youtube_comments.py`.

## Phase 5: Documentation and Release Validation

- [ ] T019 Document YouTube OAuth setup, channel discovery, quota behavior, full-sync flow, search, and analysis in `specs/015-youtube-comment-intelligence/quickstart.md`.
- [ ] T020 Add integration configuration/help text for comment sync in `tini/integrations.py` and `.env.example`.
- [ ] T021 Run focused YouTube/comment tests, dashboard tests, JavaScript syntax checks, and `make gate`.

## Dependencies

- T001-T004 establish the storage and fake API boundaries.
- US1 blocks US2 because search needs synchronized comments.
- US2 is the primary input surface for US3 analysis, while analysis storage can be designed in parallel with search.
- T019-T021 follow implementation and are required before shipping.
