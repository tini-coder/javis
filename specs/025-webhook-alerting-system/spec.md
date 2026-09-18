# Feature Specification: Generic Webhook Alerting & Event Routing

**Feature Branch**: `feature/webhook-alerting`

**Created**: 2026-09-18

**Status**: Draft

**Input**: User description: "Use webhook/event-driven architecture for alerting; Gmail is just one case among many. Need a reusable system where multiple external sources (email, lead events, calendar reminders, social/CRM updates, etc.) can emit alerts into the chat and other downstream actions without hardcoded one-off integrations."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Generic event ingestion (Priority: P1)

As a user or system integrator, I want the platform to receive events from multiple external sources through a common ingestion layer so that important updates can be surfaced consistently without integrating each case one by one.

**Why this priority**: This is the foundation of the feature. Every downstream alert behavior depends on the platform being able to accept and normalize events from more than one source.

**Independent Test**: Send a webhook payload from a test source such as Gmail or another adapter, then confirm the event is accepted, normalized, and visible in the internal event log.

**Acceptance Scenarios**:

1. **Given** a supported source emits an event, **When** the webhook request is received, **Then** the request is validated and accepted into the event pipeline.
2. **Given** a malformed payload is received, **When** validation fails, **Then** the event is rejected or logged as invalid without crashing the system.
3. **Given** a source sends a valid event, **When** processing begins, **Then** the event is converted into a canonical internal schema before routing.

---

### User Story 2 - Multi-case alert routing (Priority: P1)

As a user, I want urgent or high-priority events from different systems to appear in the chat and dashboard as relevant alerts so that I can react to them without manually checking each tool.

**Why this priority**: This is the real user-facing value — the system must turn external events into visible, actionable alerts.

**Independent Test**: Emit a test alert for an urgent email, a new lead, and a calendar reminder, then confirm they each route to the correct destination and display with the proper priority.

**Acceptance Scenarios**:

1. **Given** a high-priority email event, **When** it is processed, **Then** it is routed to the chat alert stream with an urgent or high-priority visual treatment.
2. **Given** a non-urgent event, **When** it is processed, **Then** it is routed according to its configured channel and not treated as a critical alert.
3. **Given** a new source is added, **When** a corresponding adapter is registered, **Then** its events are routed through the same event bus without custom rewiring of the chat layer.

---

### User Story 3 - Event normalization and deduplication (Priority: P1)

As a product engineer, I want all inbound source events to be normalized to one schema so that the routing and alert logic remains consistent and extensible.

**Why this priority**: Without a common contract, each source will introduce custom logic, leading to brittle and unmaintainable flows.

**Independent Test**: Submit the same event twice, with a duplicate timestamp or repeated webhook delivery, and confirm only one actionable alert is produced for the user.

**Acceptance Scenarios**:

1. **Given** two sources send semantically equivalent events, **When** they are normalized, **Then** they share the same event schema and routing metadata.
2. **Given** a duplicate event arrives, **When** deduplication runs, **Then** the duplicate is suppressed or merged into the existing alert state.
3. **Given** a source payload includes extra metadata, **When** normalization occurs, **Then** nonstandard fields remain available in the payload but do not break the core routing contract.

---

### User Story 4 - Actionable alert presentation in chat (Priority: P2)

As a user, I want urgent events surfaced in the chat with enough context and quick actions so that I can respond immediately without opening another app.

**Why this priority**: Users need fast context, not just raw webhook logs. A good alert is both visible and actionable.

**Independent Test**: Trigger an urgent email alert and verify the user sees a banner or message containing source, subject, timestamp, and action buttons such as open, summarize, and draft reply.

**Acceptance Scenarios**:

1. **Given** an alert is routed to chat, **When** it is rendered, **Then** it includes the source, priority, and a brief summary of the event context.
2. **Given** the user has an active chat session, **When** the alert fires, **Then** the alert appears in the chat stream without losing the current conversation context.
3. **Given** the alert is actionable, **When** the user clicks an action, **Then** the system either opens the relevant message or triggers the corresponding workflow.

---

### User Story 5 - Multi-source extensibility (Priority: P1)

As a future integrator, I want to add new alert sources without rewriting the routing layer so that the system supports many business cases over time.

**Why this priority**: The feature is explicitly intended to be generic, not limited to Gmail, and this requirement is the core design objective.

**Independent Test**: Register a new adapter, e.g. CRM lead event or social comment trigger, and confirm it works through the same event flow with only adapter registration and rule mapping changes.

**Acceptance Scenarios**:

1. **Given** a new source adapter is added, **When** it publishes a standard event, **Then** it appears in the same route table and can trigger any matching consumer rules.
2. **Given** the source is not enabled, **When** it emits events, **Then** they are filtered or ignored according to configuration rather than crashing the pipeline.
3. **Given** an event type is not recognized, **When** routing occurs, **Then** it falls back to a safe default behavior such as log-only or low-priority notification.

---

### Edge Cases

- What happens if the source sends a webhook repeatedly or the same event is retried? (The system MUST deduplicate or merge it.)
- What happens if a source is temporarily unavailable? (The system should enqueue or retry according to policy.)
- What happens if the event priority is higher than the user's current working context? (The system should surface a high-priority alert without stealing the full chat flow.)
- What happens if an event has no corresponding consumer rule? (The event should be logged as non-routed and still stored for audit/debugging.)
- What happens if two events arrive at the same time from different sources? (The system should maintain ordering and priority without deadlocking or dropping critical events.)

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST accept incoming webhook events or fallback polling events from external sources through a common ingestion endpoint or adapter pipeline.
- **FR-002**: The system MUST normalize all source-specific payloads into a common internal event schema with at least: `event_type`, `source`, `priority`, `occurred_at`, `entity_id`, and `payload`.
- **FR-003**: The system MUST support event deduplication and retry handling for duplicate or retried webhook deliveries.
- **FR-004**: The system MUST route events through a central dispatcher that chooses the correct consumer(s) based on the event type and configured rules.
- **FR-005**: The system MUST support multiple action sinks, including chat alerts, dashboard banners, automation triggers, and audit/event logging.
- **FR-006**: The system MUST allow new event sources to be added by registering an adapter and an optional event mapping without rewriting the chat or routing core.
- **FR-007**: The system MUST include priority levels or severity handling so urgent events can be surfaced differently from normal notifications.
- **FR-008**: The system MUST provide a low-noise fallback when a source is not configured or the event is not recognized: log-only or default-safe handling.
- **FR-009**: The system MUST keep a persistent event log for debugging, replaying, and auditing incoming alerts.
- **FR-010**: The system MUST allow a single event type, such as `email.urgent`, to trigger one or more actions such as chat alert, summary prompt, or draft-reply trigger.

### Non-Functional Requirements

- **NFR-001**: The event pipeline must be horizontally extensible without introducing one-off logic per source.
- **NFR-002**: The system should support asynchronous handling so webhook ingestion does not block user interaction in the dashboard.
- **NFR-003**: Alert rendering in chat should remain fast and lightweight to avoid harming the main conversational experience.
- **NFR-004**: Message/event payloads should be compact, structured, and auditable without exposing sensitive data beyond the configured permissions.
- **NFR-005**: The event schema and routing contract should remain stable even when new sources and alert cases are added later.

### Key Entities

- **Webhook/Event Source**: An external system that emits a notification or update to the platform.
- **Adapter**: A small gateway that ingests and normalizes a specific source format into the canonical event contract.
- **Event**: A normalized alert payload with routing metadata and source context.
- **Rule/Router**: A mapping layer that decides which consumers or actions should handle a given event.
- **Consumer**: A destination such as chat, toast banner, reminder, or automation trigger.
- **Alert Log**: A persistent record of processed, routed, and rejected events for observability.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A valid event from at least one source can be ingested and normalized through the common pipeline.
- **SC-002**: A routed event can surface in the dashboard or chat without custom one-off code in the UI layer.
- **SC-003**: The system supports at least two distinct sources using the same event contract without introducing source-specific business logic in the chat renderer.
- **SC-004**: Duplicate or retried events are deduplicated according to a defined idempotency strategy.
- **SC-005**: New sources can be added with adapter registration and routing config instead of code rewriting across the whole alert flow.

## Assumptions

- The platform already has a local dashboard and chat UI; the new feature adds a generic event pipeline rather than a new app framework.
- Webhook ingestion is the preferred realtime path, while polling-based adapters are allowed as a fallback or periodic sync for sources that do not support push events well.
- Email is only the first example of many alerting use cases, including leads, CRM opportunities, calendar reminders, social mentions, and operational system events.
- Event routing should be configured with explicit rules and priority tiers rather than hardcoded by source-specific conditionals.

## Test curl
 curl -X POST http://localhost:9000/api/webhook \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer demo-secret" \
  -d '{"source":"gmail","type":"email.urgent","priority":"high","payload":{"from":"billing@northstar.co","subject":"URGENT: payment issue22255kkkk8"}}'
