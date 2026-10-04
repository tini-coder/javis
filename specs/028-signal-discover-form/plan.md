# Implementation Plan: Signal Discover Form Simplification

**Branch**: `028-signal-discover-form` | **Date**: 2026-09-20 | **Spec**: [spec.md](spec.md)

## Summary

Simplify the existing Signal Intelligence run form to match the supplied compact reference: remove the visible region selector, retain the existing hard-coded `vietnam` request region, and tune the existing CSS layout for aligned desktop controls with responsive wrapping.

## Technical Context

**Language/Version**: Browser JavaScript without a build step; CSS; Python 3.10+ repository

**Primary Dependencies**: Existing static dashboard and browser APIs only

**Storage**: N/A; existing Signal Intelligence run API remains unchanged

**Testing**: Focused pytest contract tests and JavaScript syntax check; `make gate` before shipping

**Target Platform**: Local Linux dashboard at `#crm/signals`, desktop and narrow viewport browsers

**Project Type**: Local web dashboard

**Performance Goals**: No additional network request or rendering pass; form interaction remains immediate

**Constraints**: Reuse current classic-script patterns, no new dependency, preserve Research mode and source selection

**Scale/Scope**: One existing form and its focused UI contract tests

## Constitution Check

- **I. Legibility**: PASS. The change remains in the existing Signal Intelligence renderer and stylesheet.
- **II. Deterministic validation**: PASS. Add/adjust a deterministic UI contract assertion for the removed field and fixed region.
- **III. Footprint ladder**: PASS. Extend existing dashboard code with no dependency.
- **IV. Local-first**: PASS. No runtime data or external storage changes.
- **UI surface standards**: PASS. Preserve existing text/icon conventions and do not add emoji.
- **V. Protected main / shipping**: PASS. Implementation must remain on the topic branch and pass the release gate before PR.

## Project Structure

```text
specs/028-signal-discover-form/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── tasks.md

tini/ops/static/js/views.js       # remove visible region control and stale DOM preservation
tini/ops/static/style.css         # compact, responsive discover form layout
tests/test_signal_intelligence.py # focused source/UI contract coverage
```

**Structure Decision**: Keep the feature inside the current static Signal Intelligence view and stylesheet. The API contract already receives `region: "vietnam"`, so no backend change is planned.

## Phase 0 Research Decisions

- **Region handling**: Keep the existing `region: "vietnam"` value in `startSignalResearch()` as the single default; do not add a hidden duplicate field.
- **Form layout**: Reuse `.signal-run-form` and existing controls, changing only markup and CSS needed to align category, sources, and submit controls like the reference.
- **State preservation**: Remove the `signal-region` read/write preservation code because the control will no longer exist.

## Phase 1 Design Summary

- No data model or API contract changes.
- `views.js` renders no `signal-region` element and still submits Vietnam.
- `style.css` provides the compact row and responsive wrap behavior.
- Existing Signal Intelligence tests receive contract assertions for the new form shape.

## Post-Design Constitution Check

- **Legibility**: PASS. One UI surface, one existing request path.
- **Deterministic validation**: PASS. Static source assertions plus syntax and focused tests cover the behavior.
- **Footprint/local-first/UI constraints**: PASS. No dependency, storage, auth, or unrelated view changes.
