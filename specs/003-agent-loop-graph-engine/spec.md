# Feature Specification: Agent Loop Execution Engine & Graph Workflow Routing

**Feature Branch**: `feature/agent-loop-graph-engine`

**Created**: 2026-09-08

**Status**: Draft

**Input**: User description: "Core agent loop execution engine with multi-provider model routing and opt-in graph workflow engine with fail-open safety"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Multi-Provider Pluggable LLM Agent Loop (Priority: P1)

As a system, I want the agent loop to execute turns deterministically using pluggable LLM model providers (Anthropic, OpenAI, Gemini, DeepSeek, Kimi, GLM, OpenRouter) so that the user can seamlessly switch model backends without changing application code.

**Why this priority**: The agent loop is THE core engine of tini-agent; provider neutrality and wire-format translation are essential.

**Independent Test**: Can be tested by executing single and multi-turn tool calls across two different model providers and verifying identical output formats.

**Acceptance Scenarios**:

1. **Given** a user query requiring tool execution, **When** the agent loop processes the request with Provider A (Anthropic), **Then** tool calls are parsed, executed, and results returned to the loop seamlessly.
2. **Given** the same user query, **When** configured to use Provider B (OpenAI/Gemini), **Then** the wire format adapter translates inputs/outputs identically.

---

### User Story 2 - Graph Workflow Engine with Fail-Open Safety (Priority: P2)

As a system designer, I want complex multi-step workflows (e.g., triage, multi-agent delegation) to execute as structured nodes in a Directed Acyclic Graph (DAG), where any node failure automatically fails open back to the plain agent loop.

**Why this priority**: Graph structures provide opt-in organization around the loop without introducing brittle execution bottlenecks.

**Independent Test**: Can be tested by triggering a graph workflow, simulating a node failure, and verifying that execution safely transitions to the plain agent loop without crashing or dropping user context.

**Acceptance Scenarios**:

1. **Given** a multi-step graph workflow, **When** all nodes succeed, **Then** execution completes following defined graph edges.
2. **Given** a failing node in a graph workflow, **When** an exception occurs within the graph node, **Then** the graph engine catches the failure and delegates the turn to the plain agent loop ("fail open").

---

### User Story 3 - Working Memory & Session Context Assembly (Priority: P3)

As an agent runtime, I want each turn to assemble system instructions (`SOUL.md`), active skills, relevant long-term memory, and conversation history into a unified prompt context so that model decisions are fully informed.

**Why this priority**: Ensures consistent persona, guidelines, and memory context for every turn.

**Independent Test**: Can be tested by calling `session.py` context assembly and asserting that system persona, memories, active skills, and chat history are present in correct sequence.

**Acceptance Scenarios**:

1. **Given** an active session, **When** context assembly runs, **Then** `SOUL.md` rules appear first, followed by active skills, retrieved memories, and recent dialogue turns.

---

### Edge Cases

- What happens when a model provider returns a rate limit (429) or temporary API failure? (System MUST retry with backoff or fall back to an alternate configured provider).
- How does the loop handle infinite tool-call recursion? (System MUST enforce a maximum tool iteration limit per turn, e.g., 10 iterations, returning a limit notice).
- What happens if a tool execution raises an unhandled Python exception? (System MUST capture the exception message, present it to the model as a tool error result, and allow the model to recover).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a unified agent execution loop (`loop/agent.py`) supporting tool invocation iterations.
- **FR-002**: System MUST support pluggable LLM model adapters (`loop/models.py`) with standard wire format mapping.
- **FR-003**: System MUST assemble working memory context (`SOUL.md` + skills + memories + history) before sending prompts to models.
- **FR-004**: System MUST support graph-based workflow execution (`graph/engine.py` and `graph/nodes.py`).
- **FR-005**: System MUST enforce a fail-open policy where graph node failures fall back to the basic agent loop.
- **FR-006**: System MUST enforce configurable maximum tool call depth limits per conversation turn.

### Key Entities

- **Agent Turn**: Single request-response iteration containing input prompt, system context, model response, tool calls, and final answer.
- **Model Adapter**: Provider abstraction handling request formatting, token parsing, and response normalization.
- **Graph Node**: Atomic execution unit in a workflow graph (can wrap a single agent loop turn or specialized logic).
- **Session State**: Transient state tracking active conversation history, tokens used, and current loop status.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Single-turn prompt assembly and execution overhead (excluding LLM latency) completes in under 20ms.
- **SC-002**: 100% of graph node failures fail open gracefully to plain agent loop without losing user context.
- **SC-003**: Provider switching requires zero modifications to tool implementations or graph node code.
- **SC-004**: Tool call depth limit prevents infinite loops 100% of the time.

## Assumptions

- Provider API keys (ANTHROPIC_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY, etc.) are supplied via environment variables.
- Standard tool definitions follow OpenAI/Anthropic function calling schema conventions.
