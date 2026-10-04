# Quickstart: Signal Discover Form Simplification

1. Start the local dashboard with the repository's normal command.
2. Open `#crm/signals` and select `Discover opportunities`.
3. Verify the form shows category, sources, and the Discover button; verify no region selector is visible.
4. Submit with the default source and inspect the request or test stub. Confirm the payload contains `region: "vietnam"`.
5. Resize to a narrow viewport and verify controls wrap without overlap.
6. Run focused validation:

```text
node --check tini/ops/static/js/views.js
uv run pytest -q tests/test_signal_intelligence.py
```

Expected result: the focused tests pass and the form remains usable in desktop and narrow layouts.
