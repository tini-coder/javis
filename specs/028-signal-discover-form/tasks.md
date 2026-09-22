# Tasks: Signal Discover Form Simplification

**Input**: Design documents from `/specs/028-signal-discover-form/`

## Phase 1: Setup

- [x] T001 Confirm the existing Signal Intelligence form and focused test surface in `tini/ops/static/js/views.js`, `tini/ops/static/style.css`, and `tests/test_signal_intelligence.py`

## Phase 2: User Story 1 - Run Discover with a Focused Compact Form

**Goal**: Remove the visible region selector, keep Vietnam as the request default, and match the supplied compact layout.

**Independent Test**: Inspect the rendered Discover form and submit through the existing request path; verify no `signal-region` control is rendered, `region` is `vietnam`, and the CSS keeps controls usable at narrow widths.

- [x] T002 [US1] Remove the `signal-region` select markup from `renderSignalIntelligenceHTML()` in `tini/ops/static/js/views.js`
- [x] T003 [US1] Remove obsolete `signal-region` value preservation code from `loadSignalOverview()` in `tini/ops/static/js/views.js`
- [x] T004 [US1] Preserve the fixed `region: "vietnam"` submission in `startSignalResearch()` and add/update the UI contract assertions in `tests/test_signal_intelligence.py`
- [x] T005 [US1] Tune `.signal-run-form` and related control styles in `tini/ops/static/style.css` to match the reference row and wrap cleanly on narrow viewports
- [x] T006 [US1] Run `node --check tini/ops/static/js/views.js` and `uv run pytest -q tests/test_signal_intelligence.py`

## Phase 3: Polish

- [x] T007 Review the rendered `#crm/signals` form at desktop and narrow widths using `specs/028-signal-discover-form/quickstart.md`
- [ ] T008 Run `make gate` before shipping the completed change

## Dependencies & Execution Order

- T001 precedes all implementation tasks.
- T002 and T003 can be implemented together in `views.js`.
- T004 and T005 can proceed in parallel after T001.
- T006 depends on T002 through T005.
- T007 depends on T006; T008 is the final repository gate.

## MVP Scope

T001 through T006 deliver the complete requested behavior. T007 and T008 are final validation and release-gate tasks.
