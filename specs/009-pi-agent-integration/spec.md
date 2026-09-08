# Feature Specification: Pi Coding Agent Integration & Subprocess Delegation

**Feature Branch**: `feature/pi-agent-integration`

**Created**: 2026-09-08

**Status**: Draft

**Input**: User description: "Integration of pi coding agent into tini-agent orchestrator via subprocess JSON event stream, tool extension hooks, skills inheritance, and delegated coding execution"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Subprocess Event Stream Integration (Priority: P1)

As a primary agent (tini), I want to delegate coding tasks to pi (`pi --mode json`) via a subprocess event stream so that pi executes code in an isolated session while streaming structured tool events and token usage back to tini.

**Why this priority**: pi provides specialized local coding capabilities without inflating tini's primary context window.

**Independent Test**: Can be tested by executing a delegated coding task via `tini/tools/experimental.py`, reading JSON lines from `pi --mode json`, and verifying that events stream back to the UI/log.

**Acceptance Scenarios**:

1. **Given** a delegated coding prompt, **When** tini spawns `pi --mode json`, **Then** stdout JSON event stream is parsed and forwarded to tini's arena terminal viewer.
2. **Given** pi token consumption during execution, **When** the session finishes, **Then** total tokens are recorded into tini's usage ledger.

---

### User Story 2 - Environment & Tool Extension Injection (Priority: P2)

As a maintainer, I want delegated pi instances to inherit repository-level skills (`.agents/skills/`) and extension hooks (`.pi/extensions/`) so that pi complies with repo safety rules and project-specific tools.

**Why this priority**: Ensures delegated sub-agents adhere to project safety boundaries (e.g. read-only guardrails and custom battle tools).

**Independent Test**: Can be tested by invoking `_project_pi_flags()` and verifying that `--extension` and `--skill` flags are properly appended to the `pi` command execution string.

**Acceptance Scenarios**:

1. **Given** a repository with custom skills in `.agents/skills/`, **When** pi is spawned by tini, **Then** `--skill` flags are automatically injected.
2. **Given** a safety extension in `.pi/extensions/`, **When** pi attempts a restricted action (e.g. deleting `.tini`), **Then** the extension blocks the tool call and returns a descriptive refusal string back to pi.

---

### User Story 3 - Progressive Skill & Extension Composition (Priority: P3)

As a developer, I want pi to support multi-scope skill discovery (`~/.pi/agent/skills/`, `<repo>/.pi/skills/`) and typed extension composition so that capabilities can be extended without modifying core agent code.

**Why this priority**: Enables modular extension of coding tools and skill knowledge.

**Independent Test**: Test loading custom skills and extensions in pi, verifying that skill instructions load progressively and extension tool calls run with proper parameter validation.

**Acceptance Scenarios**:

1. **Given** a custom skill with `SKILL.md`, **When** referenced by pi, **Then** only skill metadata is loaded initially, and full body content is loaded on demand.
2. **Given** a custom TypeScript extension registering a tool, **When** pi model invokes the tool, **Then** extension handler executes and returns results to the model loop.

## Functional Requirements

- **FR-001**: Subprocess execution MUST use `pi --mode json` for structured stdout event streaming.
- **FR-002**: Tini MUST forward repo-level flags (`--extension`, `--skill`) to delegated pi instances.
- **FR-003**: Tool call refusals from extension hooks MUST be formatted as plain tool outputs so the agent loop can adapt without crashing.
- **FR-004**: Session logs MUST be preserved in JSONL format for auditability and session time-travel.

## Success Criteria

- **SC-001**: Delegated pi executions reliably stream stdout JSON events to tini orchestrator within 500ms latency.
- **SC-002**: Safety extension blocks restricted filesystem actions 100% of the time.
- **SC-003**: Skill discovery loads zero unnecessary tokens into initial context until explicitly referenced.
