# Tasks: Knowledge View Modes

## Phase 1: Implementation

- [x] **T001** [US1] Add client-side table/map view state, view controls, and map renderer while preserving filtering and source actions · `tini/ops/static/js/views.js`
- [x] **T002** [US1] Add responsive Obsidian-like map, group, node, and active-toggle styles · `tini/ops/static/style.css`

## Phase 2: Polish

- [x] **T003** [US1] Add focused regression coverage for both render modes, filtering preservation, and source visibility · `evals/deterministic/test_knowledge_sources.py`
- [x] **T004** [US1] Run the focused knowledge test and JavaScript syntax validation against the changed surface · repository validation

Dependency: T001 and T002 form the implementation surface; T003 verifies the render contract; T004 runs after the implementation and test changes.