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

### Google Drive import

1. Complete Google Drive OAuth first; the connector uses a read-only Drive scope and stores the token locally.
2. Open a Drive file URL such as `https://drive.google.com/file/d/1AbCdEfGhIj/view` and copy the segment between `/d/` and `/view` as the File ID.
3. In Knowledge, choose **Add source**, switch to **Import from Google Drive**, and enter the File ID or full Drive file URL.
4. Select an allowed Knowledge group and optional expiry date, then import the file.
5. Confirm one Knowledge document appears with the Drive title and a ready version.
6. Import the same unchanged File ID again and confirm no duplicate source or unnecessary version is created.
7. Change the Drive file, import the same File ID again, and confirm the existing document receives a new version while the prior version remains readable.

## Release validation

Run the full deterministic gate before planning implementation completion or shipping:

```bash
make gate
```

The feature is not ready to ship if deterministic tests or lint fail.
