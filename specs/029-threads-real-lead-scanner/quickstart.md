# Quickstart: Threads Real Lead Scanner

## Deterministic validation

1. Prepare observed Threads fixtures in `tests/fixtures/threads.py` containing stable IDs, source URLs, text, author data, and timestamps.
2. Inject the fixture provider into `ThreadsScanner`.
3. Run valid, empty, duplicate, malformed, blocked, timeout, and partial-result scenarios.
4. Verify no generated names, contacts, IDs, URLs, or timestamps appear in returned or persisted records.
5. Run the focused tests:

```text
uv run pytest -q tests/test_social_leads.py tests/test_threads_scanner.py evals/deterministic/test_social_leads.py
```

Expected result: valid observed records persist once, invalid/unavailable records do not create leads, and scan job status distinguishes completed empty from partial/failed access.

## Optional live smoke test

Only with an authorized Threads provider/session:

1. Configure the Threads channel in `#crm/scan` with one keyword and a small limit.
2. Start one scan and inspect the job outcome.
3. Open each result's original Threads source before using it in CRM.
4. Confirm provider/session failure is reported rather than producing sample records.

Live access is not part of the deterministic release gate and must not be required for tests.
