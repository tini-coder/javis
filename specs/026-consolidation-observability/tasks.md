# Tasks: Memory Consolidation Observability and Bounded Retry

## Phase 1: Outcome Contract and Batch Safety

- [ ] **T001** Add failing deterministic tests for structured due/not-due/success/failure outcomes and safe error redaction · `evals/deterministic/test_consolidation.py`
- [ ] **T002** Add a documented bounded-row configuration setting · `tini/config.py`, `.env.example`
- [ ] **T003** Select complete, oldest-first capped batches and return a structured consolidation outcome · `tini/memory/consolidation.py`
- [ ] **T004** Preserve all selected rows on model/persistence/invalid-output failure and cover it with regression tests · `tini/memory/consolidation.py`, `evals/deterministic/test_consolidation.py`

## Phase 2: Dashboard Observability

- [ ] **T005** Retain the latest safe consolidation outcome on `Memory` and expose it from dashboard state · `tini/memory/__init__.py`, `tini/ops/dashboard.py`
- [ ] **T006** Render status, batch size, failure guidance, and zero-fact success distinctly in Memory > Consolidation · `tini/ops/static/js/views.js`
- [ ] **T007** Add dashboard/UI contract coverage for visible failure status without credential leakage · `evals/deterministic/test_dashboard_routes.py`, `evals/deterministic/test_static_assets.py`

## Phase 3: Verification

- [ ] **T008** Run focused deterministic tests, lint, and the release gate; verify the existing 116-row backlog remains unchanged until a live user-triggered turn retries it · `evals/deterministic/test_consolidation.py`, `Makefile`

## Dependencies

T001-T004 establish the safe backend contract. T005-T007 consume that contract. T008 follows all implementation tasks.
