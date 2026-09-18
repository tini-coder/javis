# Implementation Plan: CRM Overview Dashboard

**Branch**: `feature/crm-overview`  
**Date**: 2026-09-18  
**Spec**: [spec.md](spec.md)

## Summary

Replace the CRM inbox page with an Overview-first CRM dashboard matching the provided design. The overview page includes a KPI row, lead trend line chart, and sales pipeline funnel, while the CRM sidebar route no longer exposes the Gmail inbox entry.

## Technical Context

- Frontend: classic static JS renderer with hash-based navigation in `tini/ops/static/js/main.js` and view templates in `tini/ops/static/js/views.js`.
- Layout shell: `tini/ops/static/index.html` owns the sidebar and page structure.
- Existing CRM data and route handlers live in the same static JS namespace and can be re-used for the Overview state.
- This work is UI-only and should remain deterministic: use static sample data and no new dependencies.

## Current Gaps

1. CRM default route enters the social lead scanner or inbox state instead of Overview.
2. CRM sidebar still includes the Gmail inbox item.
3. There is no Overview screen that matches the mockup KPI/chart/funnel composition.
4. Any old CRM inbox route still resolves to the previous Gmail view instead of the overview-first flow.

## Design

1. Update the CRM sidebar links so the CRM section exposes Overview first and removes the Inbox item.
2. Update the route default so `#crm` and `#crm/overview` resolve to the Overview page.
3. Add a new Overview view to `VIEWS.crm` that renders the mockup layout:
   - KPI cards row with totals and month-over-month delta
   - lead overview chart with the provided month pattern
   - sales pipeline funnel stages with the provided numbers and colors
4. Keep the existing `#crm/scan` and `#crm/leads` pages working but ensure they are not the default path once Overview is active.
5. Keep the implementation local to the static JS layer; no backend or API change is required for the first milestone.

## Constitution Check

| Principle | Assessment |
|---|---|
| Clear, readable core | PASS: keep the current JS view pattern and only swap the CRM default state. |
| No new default dependency | PASS: pure static HTML/CSS/JS, no new package needed. |
| No fabricated data | PASS: use explicit sample values from the provided mockup and keep the page deterministic. |
| Deterministic release gate | PASS: add a route-level regression test for default CRM Overview behavior and no inbox link. |
| Privacy | PASS: no Gmail or external data access is required for this screen. |
| Footprint discipline | PASS: single route + one Overview renderer, no broad refactor. |

## Project Structure

```text
specs/024-crm-overview/
  spec.md
  plan.md
  tasks.md

tini/ops/static/index.html
tini/ops/static/js/main.js
tini/ops/static/js/views.js
```

## Validation Strategy

- Run the focused deterministic tests for the CRM route and static page contract.
- Verify the sidebar no longer contains the inbox link and the default CRM route resolves to Overview.
- Inspect the rendered page locally in the dashboard to confirm the KPI row, lead chart, and pipeline layout match the mockup.
