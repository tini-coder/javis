# Implementation Plan: Signal Intelligence Page

**Branch**: `027-signal-intelligence-page` | **Date**: 2026-09-19 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/027-signal-intelligence-page/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Add a Signal Intelligence page under the existing CRM dashboard shell. The page will
offer two entry modes over one pipeline: Research mode accepts an optional topic or
category, while Discover mode starts from sources plus optional region/category
constraints and returns ranked emerging opportunities. Both modes display normalized
signals, deduplicated demand clusters, intent and trend evidence, opportunity scoring
factors, product matches, and explicit next actions. The first implementation will
use the existing stdlib dashboard, SQLite runtime storage, and a small canonical
signal input contract. Source connectors and crawling remain separate producers.

## Technical Context

<!--
  ACTION REQUIRED: Replace the content in this section with the technical details
  for the project. The structure here is presented in advisory capacity to guide
  the iteration process.
-->

**Language/Version**: Python 3.10+ and browser JavaScript without a build step

**Primary Dependencies**: Python standard library, existing stdlib HTTP dashboard, existing Lucide/static UI assets

**Storage**: Existing SQLite runtime database under `.tini/`; no new external datastore

**Testing**: pytest unit tests, deterministic dashboard contract tests, `make gate`

**Target Platform**: Local Linux dashboard at `127.0.0.1:9000`, desktop and narrow viewport browsers

**Project Type**: Local web dashboard with Python service and static frontend

**Performance Goals**: Completed run summary and first opportunity should render in the existing dashboard refresh cycle; filtering and sorting should be client-side for the loaded result set

**Constraints**: local-first, no new default dependency, no private or unauthorized source access, partial source failure must not erase successful results, no fabricated opportunity data

**Scale/Scope**: one authenticated local operator, one active research result at a time in the initial page, bounded result payload suitable for the existing dashboard

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Legibility & Four-Pillar Architecture**: PASS. The page is an edge/dashboard surface and keeps source collection, analysis, and UI contracts separate.
- **II. Deterministic Evals**: PASS. Pure normalization, scoring, route, and payload behavior will receive offline tests; no judge tests are required for the page contract.
- **III. Footprint Ladder**: PASS. This extends the existing dashboard and ops modules without a new dependency or core tool.
- **IV. Local-First & Data Protection**: PASS. Runtime records stay in `.tini/`; source permissions and provenance are preserved.
- **UI surface standards**: PASS. The page will use existing icon patterns and no emoji in user-facing copy.
- **V. Protected main / shipping**: PASS for implementation workflow; implementation must remain on the topic branch and pass `make gate` before PR.

## Project Structure

### Documentation (this feature)

```text
specs/[###-feature]/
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
├── db.py                              # add bounded Signal Intelligence tables/migrations
├── ops/
│   ├── dashboard.py                   # register read/run/action endpoints and permissions
│   ├── signal_intelligence.py         # canonical inputs, clustering, scoring, persistence
│   └── static/
│       ├── index.html                  # add CRM > Signals navigation entry
│       └── js/
│           ├── main.js                 # route title and legacy/default route behavior
│           └── views.js                # page renderer, filters, detail drawer, actions

tests/
└── test_signal_intelligence.py         # domain and persistence behavior

evals/deterministic/
├── test_dashboard_routes.py            # public route contract additions
└── test_signal_intelligence_page.py    # UI/API contract and safety assertions
```

**Structure Decision**: Extend the existing local dashboard and ops layer. Keep
business rules in a focused `signal_intelligence.py` module rather than adding a
second service or putting scoring logic in the browser. Keep UI state and rendering
in the existing classic-script `views.js` pattern.

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| None | N/A | The design reuses the existing dashboard, database, auth, and test surfaces. |

## Phase 0 Research Decisions

- **Canonical source boundary**: connectors produce source observations; the page consumes a stable canonical signal shape. This keeps Facebook, Reddit, YouTube, and future sources out of the dashboard renderer.
- **Initial storage**: SQLite is sufficient for the local operator and matches the existing `.tini/` runtime. A later scale-out can migrate the same entities without changing the page contract.
- **Scoring**: store component values and a human-readable rationale, not only a single opaque opportunity score. Intent and trend remain separate dimensions.
- **Deduplication**: use deterministic fingerprints first, then a replaceable similarity hook for future semantic clustering. Do not claim semantic deduplication until evidence supports it.
- **Run behavior**: persist partial results and source limitations. A failed source cannot invalidate completed source observations.
- **Actions**: save content opportunities and product matches as explicit records linked to a cluster; handoff to CRM only when the existing CRM contract is available.

## Phase 1 Design Summary

- `data-model.md` defines Research Run, Raw Signal, Demand Cluster, Opportunity, Product Match, Content Opportunity, and Evidence records plus state transitions.
- `contracts/signal-intelligence-api.md` defines the read, run, and action payloads used by the page.
- `quickstart.md` defines an offline seeded validation path and the focused test commands.

## Post-Design Constitution Check

- **Legibility**: PASS. Collection, domain interpretation, persistence, API, and rendering remain separate.
- **Deterministic validation**: PASS. The design is testable with seeded records and no network or model key.
- **Footprint/local-first/UI constraints**: PASS. No new dependency, no external runtime requirement, no secrets in evidence payloads, and no emoji UI copy.
| [e.g., Repository pattern] | [specific problem] | [why direct DB access insufficient] |
