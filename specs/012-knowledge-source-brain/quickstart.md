# Quickstart: Knowledge Source Brain

## Prerequisites

- Python 3.11+ available through the repository's `uv` environment.
- The project dependencies installed.
- A testable local Tini home directory; use a temporary directory in automated tests.

## Deterministic validation

Run the focused feature tests:

```bash
uv run pytest -q evals/deterministic/test_knowledge_sources.py
```

Expected result: all source lifecycle, search, retrieval, provenance, permission, and failure-isolation tests pass.

Run the existing memory and dashboard route coverage:

```bash
uv run pytest -q evals/deterministic/test_memory_search.py evals/deterministic/test_retrieval_gate.py evals/deterministic/test_dashboard_routes.py
```

## Manual validation flow

1. Start the dashboard with `make dashboard`.
2. Sign in with an account that has `memory.read` and `memory.write`.
3. Open the knowledge area and upload a UTF-8 `.txt` or `.md` file containing a distinctive fact.
4. Confirm the source transitions from pending to ready and appears in the source list.
5. Search for the distinctive phrase and open the matching passage.
6. Ask the agent a question that requires the fact.
7. Confirm the answer identifies the source title and supporting passage.
8. Disable the source and ask the same question again; confirm the disabled source is not cited or retrieved.
9. Re-enable or refresh the source and confirm it becomes available again.
10. Edit the source, verify a new version is created, and confirm older answer citations remain readable.

## Release validation

Run the full deterministic gate before planning implementation completion or shipping:

```bash
make gate
```

The feature is not ready to ship if deterministic tests or lint fail.
