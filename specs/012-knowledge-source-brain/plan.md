# Implementation Plan: Knowledge Source Brain

**Branch**: `012-knowledge-source-brain` | **Date**: 2026-09-16 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/012-knowledge-source-brain/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Add a local-first knowledge-source layer that lets authorized users create, organize, refresh, search, enable, disable, and remove source content. The feature keeps source metadata and immutable versions separate from distilled semantic facts, exposes source management through the existing dashboard and memory permissions, supports read-only Google Drive imports by File ID, and extends the existing retrieval path so answers can include durable citations to the exact source version and passage used.

Version 1 is bounded to user-supplied text and document-like sources. It does not introduce autonomous web crawling, model training, or a second agent loop.

## Technical Context

**Language/Version**: Python 3.11+ with plain static JavaScript for the dashboard

**Primary Dependencies**: Python standard library, existing `anthropic`/`openai` provider clients, SQLite FTS5, existing dashboard HTTP server

**Storage**: Phase 0 research will evaluate the existing local SQLite database in `.tini/state.db` as the v1 source of truth for source content, versions, passages, preparation runs, and citation snapshots. The storage boundary must remain replaceable so future versions can add another local or hosted backend without changing the source-management and retrieval contracts.

**Testing**: `uv run pytest` deterministic evals under `evals/deterministic/`, focused dashboard route tests, memory retrieval tests, and `make gate`

**Target Platform**: Linux/macOS local-first application with the existing browser dashboard

**Project Type**: Python local assistant with a stdlib HTTP dashboard and shared agent runtime

**Performance Goals**: A known phrase search opens a relevant result in under 10 seconds; normal local source retrieval remains within the existing turn latency budget; 90% of valid source additions become searchable within 60 seconds

**Constraints**: Local-first and offline-capable by default; no new default dependency; Google Drive uses the existing optional OAuth connector and read-only scope; imports require a File ID because Drive Picker is not in scope; source preparation failures must be isolated; disabled/failed/removed sources must never enter retrieval; prior citations must remain readable after source changes

**Scale/Scope**: Single-user or small local-team runtime, existing dashboard permissions, text/document-like sources, versioned passages, direct search, agent citations, and explicit Google Drive File ID imports; no multi-tenant collaboration, Drive Picker, or web-wide crawling in v1

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Legibility & Four-Pillar Architecture**: PASS. The feature extends the existing Memory pillar and keeps source storage, retrieval, and dashboard management separable.
- **II. Gate Before Push & Deterministic Evals**: PASS. The plan adds deterministic source lifecycle, retrieval, and provenance coverage under `evals/deterministic/` and uses `make gate` before shipping.
- **III. Footprint Ladder & Edge-Driven Capability**: PASS. The feature extends existing memory and dashboard surfaces; no new core tool or default dependency is required.
- **IV. Local-First & Data Protection**: PASS. The v1 storage candidate remains in gitignored `.tini/`, source versions are preserved locally, and no destructive cleanup is implicit; future backends must preserve the same data-protection contract.
- **V. Protected Main Branch & PR-Based Shipping**: PASS. Implementation is intended for the topic-branch and PR workflow; this planning phase creates no commit or push.
- **VI. Example Isolation**: PASS. No example code or imports are needed.
- **Technical constraints**: PASS. The design reuses `memory.read`/`memory.write`, SQLite/FTS5 local search, and the current retrieval gate.

## Project Structure

### Documentation (this feature)

```text
specs/012-knowledge-source-brain/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/           # Phase 1 output (/speckit-plan command)
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
tini/
├── db.py                         # additive schema for sources, versions, passages, runs, citations
├── memory/
│   ├── knowledge/                # source store, preparation, search, provenance helpers
│   ├── __init__.py               # Memory facade integration with source retrieval
│   └── retrieval_gate.py         # existing gate remains the retrieval decision point
└── ops/
    ├── dashboard.py              # permission-guarded knowledge routes, including Drive sync
    └── static/js/
        ├── views.js              # knowledge list, detail, search, status actions, Drive import
        └── main.js               # title/navigation registration if needed

evals/deterministic/
└── test_knowledge_sources.py     # lifecycle, search, retrieval, citation, permission regressions

specs/012-knowledge-source-brain/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/knowledge-source-dashboard.md
└── tasks.md                      # generated by /speckit-tasks
```

**Structure Decision**: Extend the existing single-project Python package. Knowledge-specific logic belongs under `tini/memory/knowledge/` so the Memory pillar owns source lifecycle and search; `tini/ops/dashboard.py` and static dashboard files provide the user surface; `tini/db.py` owns additive runtime schema; deterministic behavior tests live under `evals/deterministic/`.

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| None | No constitution violations identified | The design extends existing seams without adding a new project, dependency, or core tool |
