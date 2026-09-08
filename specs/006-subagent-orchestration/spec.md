# Feature Specification: Sub-Agent Delegation & Multi-Agent Orchestration Engine

**Feature Branch**: `feature/subagent-orchestration`

**Created**: 2026-09-08

**Status**: Draft

**Input**: User description: "Native sub-agent delegation, isolated task spawning, leader-worker coordination, background execution, and atomic file-based inbox communication"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Single Sub-Agent Delegation & Result Retrieval (Priority: P1)

As a primary agent (leader), I want to delegate a discrete, context-heavy or specialized task to a sub-agent worker (`spawn_subagent`) so that the sub-agent executes in a fresh isolated context window and returns structured findings.

**Why this priority**: Sub-agents prevent main context window bloat and isolate domain-specific tasks.

**Independent Test**: Can be tested by invoking `spawn_subagent` with a specific inquiry, verifying that a sub-process/thread initializes with an isolated session, executes tools, and returns the result to the parent.

**Acceptance Scenarios**:

1. **Given** a leader agent needing an isolated search, **When** it invokes `spawn_subagent` with a specific prompt, **Then** a worker sub-agent executes in a fresh session and delivers results back to the leader.
2. **Given** a sub-agent task with explicit tool restrictions (`tool_names`), **When** spawned, **Then** the sub-agent is granted ONLY the specified tool allowlist.

---

### User Story 2 - Parallel Multi-Task Fan-Out (`spawn_subagents`) (Priority: P2)

As a leader agent, I want to fan-out independent sub-tasks concurrently across a worker pool (`spawn_subagents`) so that parallel tasks (e.g., analyzing multiple independent files) complete quickly without blocking each other.

**Why this priority**: Enables parallel execution speedups for large-scale analysis or multi-file operations.

**Independent Test**: Can be tested by spawning 3 parallel sub-agents with `spawn_subagents`, verifying thread pool execution, and collecting all 3 results upon completion.

**Acceptance Scenarios**:

1. **Given** a list of 3 independent sub-tasks, **When** `spawn_subagents` is invoked, **Then** sub-agents execute concurrently in the worker pool.
2. **Given** background mode (`background=true`), **When** spawned, **Then** the leader immediately receives `run_id` references and can query status via `get_subagent_result`.

---

### User Story 3 - Lifecycle Management & Persistence (Priority: P3)

As a system, I want to record all sub-agent runs, execution statuses, token usages, and results in `.tini/subagents.json` so that run history persists across session restarts and can be inspected via the ops dashboard.

**Why this priority**: Provides auditability, monitoring, and recovery for background sub-agent processes.

**Independent Test**: Can be tested by running sub-agents, restarting the application, and calling `list_subagents` to verify that run records remain intact.

**Acceptance Scenarios**:

1. **Given** completed or failed sub-agent runs, **When** persisted to `.tini/subagents.json`, **Then** `list_subagents` and the ops dashboard display status, execution duration, and results accurately.
2. **Given** an active sub-agent run, **When** `cancel_subagent` is invoked, **Then** execution is cancelled and status is updated to `cancelled`.

---

### Edge Cases

- What happens if a sub-agent exceeds its maximum timeout limit? (System MUST mark the sub-agent run as `timed_out`, terminate worker execution safely, and return a timeout notice).
- How does the system handle recursive sub-agent spawning? (System MUST enforce a strict depth limit `max_depth=1` to prevent unbounded sub-agent trees).
- What happens to active in-process sub-agents during an ungraceful system restart? (Interrupted sub-agents MUST be restored with status `failed` and an interruption reason on startup).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide native sub-agent tools: `spawn_subagent`, `spawn_subagents`, `list_subagents`, `get_subagent_result`, and `cancel_subagent`.
- **FR-002**: Sub-agents MUST execute in an isolated context window with explicit tool allowlist filtering.
- **FR-003**: System MUST support both synchronous execution and background async execution (`background=true`).
- **FR-004**: System MUST enforce a maximum nesting depth limit (`max_depth=1`) for sub-agent spawning.
- **FR-005**: System MUST persist all sub-agent lifecycle states and results to `.tini/subagents.json`.
- **FR-006**: System MUST enforce per-subagent timeout limits (`timeout_seconds`).

### Key Entities

- **SubTask**: Definition of a delegated task (task_instruction, label, tool_names, model_override, timeout_seconds).
- **SubAgent Run**: Record of an active or historical sub-agent execution (run_id, status, parent_session_id, output, artifacts, usage).
- **SubAgent Pool**: Worker thread pool managing concurrent sub-agent execution.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Sub-agent spawning overhead (isolation setup & thread start) completes in under 15ms.
- **SC-002**: Parallel fan-out of 4 sub-tasks completes up to 3.5x faster than sequential execution.
- **SC-003**: 100% of timed-out or cancelled sub-agents release worker pool threads without deadlocking.
- **SC-004**: All sub-agent execution logs persist to `.tini/subagents.json` across application restarts.

## Assumptions

- Sub-agent delegation is enabled when `TINI_EXPERIMENTAL=1` or when subagent tools are explicitly loaded.
- Sub-agents run in-process using isolated threads/contexts; optional Docker/worktree isolation is handled by the sandbox layer.
