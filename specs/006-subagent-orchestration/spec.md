# Feature Specification: Sub-Agent Delegation & Multi-Agent Orchestration Engine

**Feature Branch**: `feature/subagent-orchestration`

**Created**: 2026-09-08

**Status**: Draft - Hermes-inspired specialist orchestration proposed

**Input**: User description: "Native sub-agent delegation, isolated task spawning, leader-worker coordination, background execution, and atomic file-based inbox communication"

## Hermes-Inspired Extension

This feature keeps Tini's existing `SubAgentManager` as the execution substrate
and adds a specialist orchestration layer above it. Hermes patterns adopted:

- a leader agent delegates bounded work to isolated workers;
- specialists are selected by capability, not by hard-coded call sites;
- independent work fans out in parallel and returns through a shared run record;
- the leader remains responsible for synthesis, citations, and the final answer;
- every specialist has an explicit tool, model, timeout, and permission boundary.

Patterns deliberately not copied into the core: a second agent loop, implicit
self-modifying behavior, unbounded recursive delegation, or a new gateway/runtime.
The existing Tini loop stays the only model loop; orchestration is a workflow
around it.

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

### User Story 4 - Capability-Based Specialist Routing (Priority: P1)

As a leader agent, I want to route a request to named specialists such as
researcher, coder, analyst, or reviewer so that each worker receives the narrow
instructions and tools appropriate to its expertise.

**Independent Test**: Register three specialists, submit a request with two
independent capabilities, and verify that the planner creates only the allowed
specialist tasks with the expected tool and model boundaries.

### User Story 5 - Verified Multi-Agent Synthesis (Priority: P1)

As a user, I want parallel specialist findings to be checked and synthesized
by a leader so that the final response distinguishes evidence, disagreement,
and missing information instead of blindly concatenating worker output.

**Independent Test**: Give two specialists conflicting findings and verify that
the synthesis result preserves both claims, marks the conflict, and does not
present an unsupported conclusion as fact.

### User Story 6 - Automatic Specialist Routing (Priority: P1)

As a user, I want a request such as "find today's AI news" to route to the
right specialist without naming `researcher`.

**Independent Test**: Submit news, coding, analysis, review, and ambiguous
messages and verify the selected specialist or safe leader fallback.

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
- **FR-007**: System MUST define specialists as declarative specs containing a
	stable name, capability description, system prompt, allowed tools, model
	override, timeout, and output contract.
- **FR-008**: System MUST route only to registered specialists and reject unknown
	names before spawning a run.
- **FR-009**: System MUST keep orchestration depth bounded and MUST NOT allow a
	specialist to spawn another specialist by default.
- **FR-010**: System MUST support parallel fan-out for independent specialist
	tasks and deterministic result ordering by task id.
- **FR-011**: System MUST synthesize worker results through an explicit leader
	step that records sources, failures, and disagreements.
- **FR-012**: System MUST preserve the existing plain loop as the fallback when
	planning, routing, or synthesis fails.
- **FR-013**: System MUST automatically map clear user intents to registered
	specialists before orchestration.
- **FR-014**: The router MUST use cheap deterministic rules for high-confidence
	intents before invoking a model classifier.
- **FR-015**: The router MUST never return an unregistered specialist and MUST
	fall back to the leader loop for ambiguous or failed classification.
- **FR-016**: Routing decisions MUST be observable with selected specialist,
	confidence, and reason.

### Key Entities

- **SubTask**: Definition of a delegated task (task_instruction, label, tool_names, model_override, timeout_seconds).
- **SubAgent Run**: Record of an active or historical sub-agent execution (run_id, status, parent_session_id, output, artifacts, usage).
- **SubAgent Pool**: Worker thread pool managing concurrent sub-agent execution.
- **Specialist Spec**: Named capability contract used by the planner to create
	a bounded `SubAgentSpec`.
- **Orchestration Run**: Parent run containing the plan, child run ids, result
	ordering, synthesis status, and failure/disagreement metadata.
- **Routing Decision**: Specialist name, confidence, reason, and fallback state
	produced before orchestration.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Sub-agent spawning overhead (isolation setup & thread start) completes in under 15ms.
- **SC-002**: Parallel fan-out of 4 sub-tasks completes up to 3.5x faster than sequential execution.
- **SC-003**: 100% of timed-out or cancelled sub-agents release worker pool threads without deadlocking.
- **SC-004**: All sub-agent execution logs persist to `.tini/subagents.json` across application restarts.
- **SC-005**: A request with two independent specialist tasks starts both tasks
	before either result is synthesized.
- **SC-006**: Unknown specialist names and disallowed tools are rejected without
	an LLM call or child run.
- **SC-007**: A failed specialist does not erase successful findings; the final
	synthesis reports partial completion and the failed task.
- **SC-008**: High-confidence news, coding, analysis, and review prompts route
	without an additional model call.
- **SC-009**: Ambiguous prompts execute the existing leader path and do not
	spawn a specialist.

## Assumptions

- Sub-agent delegation is enabled when `TINI_EXPERIMENTAL=1` or when subagent tools are explicitly loaded.
- Sub-agents run in-process using isolated threads/contexts; optional Docker/worktree isolation is handled by the sandbox layer.
