# Implementation Plan: YouTube Comment Intelligence

**Branch**: `015-youtube-comment-intelligence` | **Date**: 2026-09-16 | **Spec**: [spec.md](spec.md)

## Summary

Extend the existing read-only YouTube integration with a local, incremental comment sync owned by a dedicated comment service. Enumerate the authenticated channel's videos, fetch every paginated comment thread and available reply, upsert stable IDs into SQLite, and expose search/review plus explicit analysis with evidence links.

## Technical Context

- Python 3.11+, existing `googleapiclient` optional YouTube dependency, plain static dashboard JavaScript.
- Existing YouTube credentials and `youtube.readonly` scope are reused; no write scope.
- SQLite `.tini/state.db` stores videos, threads/comments, sync runs, video outcomes, and analysis snapshots.
- Existing dashboard auth permissions and agent/provider layer are reused.
- API quota and partial failures require bounded pages, resumable run state, and per-video failure isolation.
- No new default dependency; analysis can use the configured provider only when explicitly requested.

## Architecture

- `tini/tools/youtube.py`: channel/video/comment API adapter and pagination boundary.
- `tini/memory/youtube_comments/`: models, SQLite store, sync service, search, and analysis result contracts.
- `tini/db.py`: additive schema and indexes.
- `tini/ops/dashboard.py`: permission-guarded sync, search, detail, and analysis routes.
- `tini/ops/static/js/views.js`: YouTube comments review/analysis surface.
- `evals/deterministic/test_youtube_comments.py`: fake API pagination, idempotency, failures, search, provenance, and analysis coverage.

## Data Integrity

Stable YouTube IDs are unique. Sync upserts current metadata, records deleted/unavailable states, and never deletes historical sync or analysis records. Analysis stores the source sync cutoff and comment IDs used as evidence.

## Validation

Run the focused deterministic comment tests, existing YouTube tests, `node --check` on changed static JavaScript, then the repository gate. Manual validation requires a connected YouTube channel with comments across multiple videos and at least one paginated response.
