# Tasks: Linear MCP Connection

**Prerequisites**: [spec.md](spec.md), [plan.md](plan.md)

## Phase 1: Setup

- [x] T001 Add a Linear MCP example configuration using `npx mcp-remote` in `examples/linear.mcp.json`.
- [x] T002 Configure the local `.tini/mcp.json` with the Linear server while preserving the existing demo server and without credentials.
- [x] T003 Document Node/npm, optional MCP installation, OAuth login, write scope, confirmation behavior, and troubleshooting in `docs/README.md`.

## Phase 2: Foundational Validation

- [ ] T004 [P] Add deterministic fixtures for configured, disconnected, and failed Linear MCP servers in `evals/deterministic/test_linear_mcp.py`.
- [ ] T005 [P] Add configuration and tool-namespace assertions for the existing MCP bridge in `evals/deterministic/test_linear_mcp.py`.

## Phase 3: User Story 1 - Connect Linear Read-Only

- [ ] T006 [US1] Ensure MCP startup continues after a missing `npx`, authentication failure, or failed Linear server and preserves native tools in `tini/tools/mcp_client.py` or its focused tests.
- [ ] T007 [US1] Add an explicit-confirmation guard for Linear issue creation in the prompt/loop/tool boundary without affecting read-only Linear queries.
- [ ] T008 [US1] Expose the Linear server state and write-confirmation setup guidance in the existing MCP tools catalog in `tini/ops/dashboard.py` and `tini/ops/static/js/views.js`.

## Phase 4: User Story 2 - Answer Open Commitment Queries

- [ ] T009 [US2] Add deterministic commitment evidence fixtures covering Monday date resolution, open/closed status filtering, assignees, links, and missing-owner ambiguity in `evals/deterministic/test_linear_mcp.py`.
- [ ] T010 [US2] Document the expected query behavior and evidence requirements for leadership-sync commitments in `docs/README.md`.

## Phase 5: User Story 3 - Create Confirmed Linear Tasks

- [ ] T011 [US3] Add deterministic coverage proving no Linear write is called before confirmation and a confirmed proposal can call the create-issue tool in `evals/deterministic/test_linear_mcp.py`.
- [ ] T012 [US3] Add the task proposal/confirmation instruction and returned issue identifier/link behavior in the session prompt and MCP tool boundary.

## Phase 6: Polish and Release Validation

- [ ] T013 Run focused Linear MCP tests, JSON validation, JavaScript syntax checks for changed assets, and `make gate`.
- [ ] T014 Review changed files for secrets, unrelated metadata churn, and accidental write-capable Linear configuration before release.

## Dependencies

- T001-T003 establish the user-facing setup path.
- T004-T005 establish the deterministic test boundary.
- US1 depends on the configuration and foundation tasks.
- US2 depends on the connected Linear tool contract but does not require write support.
- US3 depends on the prompt/loop confirmation boundary and write-capable configuration.
- T013-T014 follow all implementation tasks.

## MVP Scope

T001-T010: connect Linear through the existing MCP bridge, document OAuth setup, preserve fail-open behavior, and support evidence-based read queries.