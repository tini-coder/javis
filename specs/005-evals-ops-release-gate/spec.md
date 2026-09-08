# Feature Specification: Evaluation Harness, Tracing & Quality Release Gate

**Feature Branch**: `feature/evals-ops-release-gate`

**Created**: 2026-09-08

**Status**: Draft

**Input**: User description: "Comprehensive evaluation harness, OpenTelemetry/JSONL tracing, Compare arena, and mandatory release gate validation for tini-agent"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Deterministic Evals & Mandatory Release Gate (Priority: P1)

As a developer or maintainer, I want a deterministic evaluation test suite (`evals/deterministic/`, 0/1 pass/fail pytest) and quality release gate runner (`tini/ops/release_gate.py` invoked via `make gate`) so that regressions are caught automatically before any code lands on `main`.

**Why this priority**: "Gate before push" is a non-negotiable principle in the project constitution.

**Independent Test**: Can be tested by running `make gate` locally, introducing a test regression, and verifying that `make gate` fails with non-zero exit code and pinpoints the failing assertion.

**Acceptance Scenarios**:

1. **Given** a clean codebase passing all deterministic tests, **When** `make gate` is executed, **Then** the release gate reports green status (exit code 0).
2. **Given** a code change that breaks an existing requirement, **When** `make gate` is executed, **Then** the gate fails (exit code 1) and blocks shipping.
3. **Given** a newly discovered live bug fix, **When** submitting the fix, **Then** a corresponding regression test MUST be added under `evals/deterministic/`.

---

### User Story 2 - Operational Tracing & Telemetry (Priority: P2)

As an operator, I want all agent turns, model prompts, tool executions, and latency metrics recorded in structured JSONL trace logs (`.tini/traces/`) and optional OpenTelemetry spans so that I can inspect execution flow and debug issues.

**Why this priority**: Observability is essential for diagnosing LLM agent behaviors and tool execution failures.

**Independent Test**: Can be tested by running an agent turn, inspecting `.tini/traces/*.jsonl`, and verifying that trace ID, prompt input, model output, and tool call spans are correctly recorded.

**Acceptance Scenarios**:

1. **Given** an executed agent turn, **When** completed, **Then** a JSONL trace record containing execution metadata and timestamps is written to `.tini/traces/`.
2. **Given** trace logs, **When** requested via `show_trace.py` or dashboard, **Then** structured trace timelines are presented clearly.

---

### User Story 3 - LLM Judge Evals & Compare Arena (Priority: P3)

As an AI researcher or developer, I want to run LLM judge scoring (`evals/judge/` via DeepEval) and side-by-side prompt/model comparisons (`tini/ops/arena.py` & `compare_history.py`) so that prompt and model improvements can be evaluated quantitatively.

**Why this priority**: Enables comparative benchmark scoring of different LLM providers and system prompt variations.

**Independent Test**: Can be tested by invoking `arena.py` with two candidate model configurations on a dataset, and verifying that win/loss/tie scoreboards are recorded in `compare_history.py`.

**Acceptance Scenarios**:

1. **Given** two model configurations, **When** evaluated against a benchmark dataset, **Then** the arena executes both runs and computes quantitative score differentials.
2. **Given** judge evaluation suites, **When** API keys are missing, **Then** judge evals skip gracefully without breaking deterministic `make gate`.

---

### Edge Cases

- What happens if a test suite hangs indefinitely due to network calls? (Release gate MUST enforce timeouts on individual tests, e.g., 30s per test).
- How does tracing handle huge payload logs (e.g. multi-MB tool outputs)? (Tracing MUST truncate or summarize payload fields exceeding size thresholds while maintaining JSONL validity).
- What happens if `.tini/traces/` directory doesn't exist? (Tracing module MUST create required directories automatically).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST maintain strict separation between deterministic evals (`evals/deterministic/`) and LLM judge evals (`evals/judge/`).
- **FR-002**: System MUST provide a mandatory release gate runner (`release_gate.py`) executable via `make gate`.
- **FR-003**: System MUST record structured JSONL traces for all agent turns in `.tini/traces/`.
- **FR-004**: System MUST support OpenTelemetry tracing integration when enabled.
- **FR-005**: System MUST provide a Compare Arena scoreboard (`arena.py`, `compare_history.py`) for side-by-side model/prompt evaluations.
- **FR-006**: System MUST enforce regression test addition whenever a bug is fixed.

### Key Entities

- **Deterministic Evaluation Case**: Pytest assertion suite (input_prompt, expected_tool_call, assertion_rule).
- **Trace Record**: Structured JSONL log item (trace_id, session_id, timestamp, duration_ms, prompt, tool_calls, result).
- **Compare Result**: Match outcome between two models/prompts (candidate_a, candidate_b, score_a, score_b, winner, timestamp).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Deterministic release gate (`make gate`) runs complete test suite in under 30 seconds.
- **SC-002**: Tracing overhead adds less than 2ms latency per agent turn.
- **SC-003**: 100% of deterministic test failures cause `make gate` to return non-zero exit code.
- **SC-004**: Compare arena records 100% of benchmark trial outputs to persistent scoreboard JSONL.

## Assumptions

- Pytest is used as the underlying test runner for deterministic evals.
- LLM Judge evals require external model keys (e.g. DeepEval / OpenAI) and run separately from mandatory local gates.
