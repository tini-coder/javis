# Implementation Plan: Linear MCP Connection

**Branch**: `017-linear-mcp` | **Date**: 2026-09-17 | **Spec**: [spec.md](spec.md)

## Summary

Connect Linear's official remote MCP server through the existing stdio MCP bridge using `npx mcp-remote`. Keep reads available by default, allow issue creation only after an explicit confirmation in the conversation, document OAuth setup without storing secrets, and add deterministic coverage for configuration, isolation, tool namespacing, and commitment-answer evidence rules.

## Technical Context

- Python 3.11+, existing synchronous agent loop, and stdio MCP client in `tini/tools/mcp_client.py`.
- The optional MCP SDK is pinned below 2.0 because the bundled demo server uses the v1 FastMCP API; the bridge accepts both v1 and v2 tool schema attribute names for compatibility with external servers.
- Existing opt-in configuration is `TINI_HOME/mcp.json`; configured servers are registered as `<server>_<tool>`.
- Linear official remote endpoint: `https://mcp.linear.app/mcp`; the read-only endpoint remains available for deployments that do not need task creation.
- `npx mcp-remote` is the compatibility adapter; OAuth is handled by Linear and the adapter.
- No new Python dependency is required beyond the existing optional `mcp` extra; Node.js/npm is a runtime prerequisite for the adapter.
- No source file should contain a Linear token, API key, or user-specific workspace identifier.

## Architecture

- Keep `MCPBridge` unchanged unless focused validation proves its current stdio environment handling cannot launch `mcp-remote`.
- Add a copyable Linear configuration example under `examples/` and configure the local `.tini/mcp.json` without credentials.
- Update the MCP setup documentation and dashboard copy to explain the adapter, OAuth login, write scope, confirmation requirement, and Node/npm prerequisite.
- Add a narrow query/evidence contract in the existing eval layer rather than hard-coding Linear-specific behavior into the core loop.
- Add a prompt/loop guard that prevents a Linear write call until the current user turn has explicitly confirmed the displayed proposal.
- Preserve fail-open behavior: a failed Linear server is skipped while native tools remain usable.

## Validation

- JSON parse validation for the example configuration.
- Deterministic tests for server discovery, namespacing, failed-server isolation, read-only endpoint/configuration, and answer evidence rules.
- `node --check` for any changed dashboard JavaScript.
- Focused deterministic tests before the full release gate.

## Risks and Mitigations

- OAuth may require an interactive browser on first use; document this and do not automate credential capture.
- `npx` may be unavailable; surface a clear setup prerequisite and preserve Tini startup when the server cannot launch.
- Linear issue metadata alone may not prove a meeting commitment; require evidence and report ambiguity.