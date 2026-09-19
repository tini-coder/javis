# Feature Specification: Memory Consolidation Observability and Bounded Retry

**Feature Branch**: `fix/consolidation-observability`
**Created**: 2026-09-19
**Status**: Draft
**Input**: "Tại sao Consolidation không có fact nào?"

## Overview

Make failed memory consolidation visible and actionable. A due consolidation must process a bounded oldest-first batch rather than the entire unprocessed history. On a provider, timeout, invalid-response, or persistence error, Tini must keep the affected chat rows pending and show the safe, redacted failure reason in Memory > Consolidation.

## User Scenarios & Testing

### User Story 1 - See Why Memory Did Not Consolidate (Priority: P1)

As an operator, I want the Consolidation page to distinguish "not due", "no durable facts", and "failed" so that zero facts is explainable.

**Independent Test**: Trigger a scripted rate-limit failure after the threshold and verify pending rows remain pending while the dashboard state exposes a redacted failure status and message.

**Acceptance Scenarios**

1. Given fewer than the configured exchange threshold, when the dashboard loads, then it reports `not_due` with no error.
2. Given a due batch whose model call fails, when consolidation runs, then rows remain pending and the dashboard reports `failed` with a safe reason and retry time.
3. Given valid output containing no durable facts, when consolidation runs, then rows are marked consolidated, an episode may be stored, and the dashboard reports `completed` with zero facts.
4. Given malformed or thinking-only model output, when consolidation runs, then rows remain pending and the dashboard reports an explicit invalid-output failure.

### User Story 2 - Process Backlog Reliably (Priority: P1)

As an operator, I want a large pending history handled in small ordered batches so one long request does not repeatedly fail or starve newer memory.

**Independent Test**: Seed more pending rows than the configured batch cap, return valid JSON, and verify only the oldest cap is marked consolidated; later calls advance the backlog without rereading prior rows.

**Acceptance Scenarios**

1. A due run selects no more than the configured batch cap, always in ascending chat-log ID order.
2. A successful run marks only exactly those selected rows consolidated.
3. A failed run marks none of its selected rows consolidated.
4. The default cap is documented and configurable without adding a dependency.

## Requirements

- **FR-001**: Consolidation must return structured outcome data: status, selected row count, facts written, pending row count, and a safe error message when applicable.
- **FR-002**: Provider credentials, authorization headers, and raw model payloads must never appear in the outcome, UI, trace, or logs.
- **FR-003**: Due consolidation must select an oldest-first bounded batch; the default must be small enough for the configured low-cost model.
- **FR-004**: Failures and invalid output must preserve all selected rows as unconsolidated for a later retry.
- **FR-005**: The dashboard must display the latest consolidation status, batch size, pending count, and safe recovery guidance.
- **FR-006**: Valid zero-fact summaries remain a successful completion and must not retry forever.
- **FR-007**: Deterministic tests must cover threshold, batch cap, valid zero-fact output, provider failure, malformed output, and no data loss.

## Success Criteria

- A rate-limited OpenRouter small-model call is visible as a failed consolidation rather than an unexplained zero-fact screen.
- A 116-message backlog is processed in successive bounded batches, not sent as one prompt.
- No failure path marks chat rows consolidated or leaks secrets.
