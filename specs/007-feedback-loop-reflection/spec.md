# Feature Specification: Feedback Loop System, Online Self-Reflection & Continuous Learning

**Feature Branch**: `feature/feedback-loop-reflection`

**Created**: 2026-09-08

**Status**: Draft

**Input**: User description: "Three-tier feedback loop system including explicit user feedback (thumbs up/down + comments), online in-session reflection graph, and offline continuous learning (memory consolidation & eval dataset export)"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Explicit User Feedback Capture & Analytics (Priority: P1)

As a dashboard user, I want to submit feedback (Thumbs Up 👍 / Thumbs Down 👎, category, and comment) on any assistant response turn so that the system records user satisfaction and correction rules.

**Why this priority**: Explicit user feedback provides ground-truth training signals for error correction.

**Independent Test**: Can be tested by posting feedback via `POST /api/feedback`, querying `GET /api/feedback`, and checking feedback stats analytics.

**Acceptance Scenarios**:

1. **Given** a chat turn, **When** the user clicks Thumbs Down and submits a correction comment, **Then** a feedback record is saved in SQLite (`feedbacks` table) with rating `-1` and the comment text.
2. **Given** submitted feedback entries, **When** `GET /api/feedback/stats` is requested, **Then** aggregate metrics (total feedback, satisfaction rate %, category breakdown) are calculated accurately.

---

### User Story 2 - Online In-Session Self-Reflection Graph (Priority: P2)

As a user invoking complex tasks or the `/reflect` slash command, I want the system to run an online self-reflection workflow (`generate → evaluate → revise`) so that draft answers are automatically critiqued and refined before being returned to me.

**Why this priority**: Catches formatting, factual, or tone errors before delivering answers to users.

**Independent Test**: Can be tested by invoking `/reflect <prompt>` or triggering `tini/graph/workflows/reflect.py`, verifying that an evaluation node assesses the draft response and triggers a revision if scores fall below threshold.

**Acceptance Scenarios**:

1. **Given** a prompt processed by the reflection graph, **When** the `evaluate` node passes quality criteria, **Then** the response is returned immediately.
2. **Given** a draft response that fails evaluation, **When** the `evaluate` node provides critique, **Then** the `revise` node generates an updated draft (up to `max_visits=3`) until evaluation passes.

---

### User Story 3 - Offline Continuous Learning & Dataset Export (Priority: P3)

As a system maintainer, I want offline feedback processing (`tini/ops/feedback_loop.py`) to convert user corrections into long-term semantic memory rules (`facts` table) and export regression test datasets (`evals/dataset.jsonl`).

**Why this priority**: Closes the loop from human feedback to automated regression testing and long-term memory.

**Independent Test**: Can be tested by running `python -m tini.ops.feedback_loop --consolidate --export evals/dataset.jsonl` and verifying that new fact entries are created in memory and valid JSONL eval records are written.

**Acceptance Scenarios**:

1. **Given** negative feedback entries containing user corrections, **When** `consolidate_feedback_to_memory()` runs, **Then** correction rules are persisted into semantic memory with `source = 'feedback_loop'`.
2. **Given** stored feedback, **When** `export_feedback_to_eval_dataset()` runs, **Then** benchmark evaluation dataset items are generated in `evals/dataset.jsonl`.

---

### Edge Cases

- What happens if a user submits multiple feedbacks for the same turn ID? (System MUST update the existing feedback record rather than creating duplicate entries).
- How does the reflection graph handle persistent evaluation failures? (System MUST cap revision loops at `max_visits=3` and return the best available revision to prevent infinite loops).
- What happens if offline consolidation processes empty or spam feedback comments? (System MUST filter out comments shorter than min length thresholds before adding them to semantic memory).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST store explicit feedback (rating, category, comment, turn_id, session_id) in SQLite (`feedbacks` table).
- **FR-002**: System MUST provide API endpoints (`POST /api/feedback`, `GET /api/feedback`, `GET /api/feedback/stats`) on the ops dashboard.
- **FR-003**: System MUST provide an online self-reflection workflow (`reflect.py`) with a `max_visits=3` safety cap.
- **FR-004**: System MUST support the `/reflect` slash command in chat interfaces.
- **FR-005**: System MUST provide offline feedback consolidation (`feedback_loop.py`) to write user corrections into semantic memory.
- **FR-006**: System MUST support exporting collected feedback items into `evals/dataset.jsonl` for regression testing.

### Key Entities

- **Feedback Record**: Individual user feedback entry (id, session_id, turn_id, rating, category, comment, created_at).
- **Reflection State**: In-session graph state tracking draft text, critique comments, iteration count, and quality score.
- **Eval Dataset Item**: Exported regression test case derived from user feedback (prompt, expected_behavior, feedback_category).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Feedback submission API (`POST /api/feedback`) responds in under 10ms.
- **SC-002**: In-session reflection self-correction improves response quality pass rate by >25% on complex prompts.
- **SC-003**: 100% of valid user feedback corrections are successfully exported to `evals/dataset.jsonl`.
- **SC-004**: Revision cap strictly prevents reflection graph loops from exceeding 3 iterations.

## Assumptions

- Feedback system uses local SQLite (`state.db`) for storage.
- Evaluation metrics in the reflection graph rely on configured LLM evaluation criteria.
