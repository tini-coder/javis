# Quickstart: Signal Intelligence Page

## Prerequisites

- Python 3.10+ and the repository environment are available.
- No external source credentials or network access are required for the deterministic validation path.
- Runtime data remains in `.tini/`; do not run any cleanup or seed command that wipes it without explicit approval.

## Focused validation

Run the domain and page contract tests:

```bash
pytest -q tests/test_signal_intelligence.py evals/deterministic/test_signal_intelligence_page.py evals/deterministic/test_dashboard_routes.py
```

Expected outcome: canonical signals validate, duplicate fingerprints collapse, run states preserve partial results, score components remain visible, and the dashboard route/API/UI contract is present.

## Manual dashboard check

1. Start the existing dashboard with `make dashboard`.
2. Open `http://localhost:9000/#crm/signals`.
3. With a seeded completed run, verify the summary metrics, ranked opportunity list, source coverage, confidence rationale, and filter controls.
4. Open a cluster and verify WHAT/WHY/BUY/WHEN/ACTION plus evidence provenance.
5. Create a content opportunity and verify it remains linked to the cluster and source date.
6. Simulate one unavailable source and verify the page shows partial coverage while keeping successful results.
7. Clear the run data only through an approved test fixture or isolated temporary home; do not wipe the user's `.tini/` runtime.

## Full gate

```bash
make gate
```

The full gate remains the required pre-PR validation. Any external connector tests belong to their connector feature and must not make the page's deterministic tests require network access or provider keys.