# Feature Specification: Sequence Builder

**Feature Branch**: `016-sequence-builder`
**Created**: 2026-09-16
**Status**: Draft
**Input**: User request: "cần màn hình xây kịch bản chuỗi, page này nằm trên page Knowledge"

## User Scenarios & Testing

### User Story 1 - Create and Edit a Sequence (Priority: P1)

As a CRM operator, I want to build an automation sequence visually so that I can design outreach steps without writing code.

**Independent Test**: Open the Sequence Builder under Knowledge, add action, delay, condition, tag/status, and safeguard nodes, connect them, save, reload, and confirm the same graph and settings are preserved.

**Acceptance Scenarios**:

1. **Given** the user opens Knowledge, **When** they choose Sequence Builder, **Then** a dedicated visual canvas and node palette appear without the CRM Scan/Lead tabs.
2. **Given** a sequence is open, **When** the user drags a node from the palette onto the canvas, **Then** the node appears with editable configuration and stable identity.
3. **Given** two compatible nodes exist, **When** the user connects their ports, **Then** the edge is visible and the sequence validates the connection.
4. **Given** a node has invalid or missing configuration, **When** the user saves, **Then** the UI identifies the node and explains what must be fixed.
5. **Given** a valid sequence is saved, **When** the user reloads the page, **Then** node positions, edges, settings, name, status, and version are preserved.

### User Story 2 - Configure Communication and Logic Blocks (Priority: P1)

As a CRM operator, I want communication, delay, condition, and tagging blocks so that one sequence can handle real outreach logic.

**Independent Test**: Configure each supported block type and verify the saved definition contains the expected action, delay, condition branches, tag/status mutation, and message/template settings.

**Acceptance Scenarios**:

1. **Given** an Action block is added, **When** the operator chooses Email, Facebook DM, LinkedIn DM, Threads DM, or YouTube comment reply, **Then** the block exposes the channel-specific recipient and message/template fields.
2. **Given** a Delay block is added, **When** the operator sets a duration in hours or days, **Then** the next step cannot run before that delay elapses.
3. **Given** a Condition block is added, **When** the operator chooses Email opened, Link clicked, or Lead replied, **Then** the block exposes true/false branches.
4. **Given** a Tagging/Status block is added, **When** the operator chooses a tag or CRM status, **Then** the resulting mutation is shown in the node summary and saved in the sequence definition.
5. **Given** a YouTube comment reply action is configured, **When** the sequence is validated, **Then** it requires an authorized YouTube connection and reply policy before activation.

### User Story 3 - Safeguard and Operate Sequences (Priority: P1)

As a CRM operator, I want automatic stop safeguards and clear sequence controls so that automation stops when a lead responds or converts.

**Independent Test**: Activate a sequence with stop-on-reply and stop-on-conversion enabled, simulate each event, and verify no later action is scheduled for that lead.

**Acceptance Scenarios**:

1. **Given** a sequence has stop-on-reply enabled, **When** a lead replies, **Then** the sequence stops before the next outbound action and records the stop reason.
2. **Given** a sequence has stop-on-conversion enabled, **When** a lead becomes converted/won, **Then** pending actions are cancelled and the sequence records the conversion stop reason.
3. **Given** a sequence is inactive or invalid, **When** a trigger attempts to start it, **Then** no outbound action is sent.
4. **Given** a sequence has active or stopped runs, **When** the operator opens its activity, **Then** each run shows current step, status, timestamps, and failure/stop reason.
5. **Given** an external channel action fails, **When** execution records the failure, **Then** the sequence does not silently advance and the operator can retry or stop the run.

## Functional Requirements

- **FR-001**: The app MUST provide a dedicated Sequence Builder entry under the Knowledge area, expected at `#crm/knowledge/sequence`.
- **FR-002**: The app MUST support a visual node canvas with stable node IDs, editable positions, typed ports, and directed edges.
- **FR-003**: The app MUST support Action blocks for Email, Facebook DM, LinkedIn DM, Threads DM, and YouTube comment reply.
- **FR-004**: The app MUST support Delay blocks with hours/days duration and validation against negative or missing values.
- **FR-005**: The app MUST support Condition blocks for Email opened, Link clicked, and Lead replied, each with true/false branches.
- **FR-006**: The app MUST support Tagging/Status blocks that add a tag or change a CRM lead status.
- **FR-007**: The app MUST support a safeguard configuration with stop-on-reply and stop-on-conversion switches.
- **FR-008**: The app MUST validate that a sequence has a start path, no invalid edges, configured required fields, and no unreachable active nodes before activation.
- **FR-009**: The app MUST save sequence definitions, versions, active status, timestamps, and last validation result in local storage owned by the CRM/automation domain.
- **FR-010**: The app MUST preserve prior sequence versions when an active sequence is edited or replaced.
- **FR-011**: The app MUST record sequence runs, current node, action status, timestamps, retries, and stop/failure reasons.
- **FR-012**: The app MUST prevent outbound actions for inactive, invalid, stopped, or converted runs.
- **FR-013**: The app MUST require the relevant connector and permission before activating a channel-specific Action block.
- **FR-014**: The app MUST not send duplicate actions when a run is retried or a worker restarts; action execution needs an idempotency key.
- **FR-015**: The app MUST enforce existing CRM permissions for viewing, editing, activating, and inspecting sequence runs.
- **FR-016**: The app MUST show a readable activity/history view for sequence runs and action outcomes.

## Key Entities

- **Sequence**: Named automation definition with status, safeguards, version, and timestamps.
- **Sequence Node**: Typed block with configuration and canvas position.
- **Sequence Edge**: Directed connection between compatible node ports.
- **Sequence Version**: Immutable saved definition used by active or historical runs.
- **Sequence Run**: One lead's execution state through a sequence version.
- **Sequence Action Attempt**: Idempotent outbound action record with result, retry count, and external reference.
- **Safeguard Policy**: Stop-on-reply and stop-on-conversion behavior attached to a sequence version.

## Success Criteria

- **SC-001**: An operator can create and save a valid five-node sequence in under 3 minutes.
- **SC-002**: 100% of invalid sequences are blocked from activation with a node-specific explanation.
- **SC-003**: Reloading a saved sequence preserves 100% of nodes, edges, configuration, positions, and safeguard settings.
- **SC-004**: Simulated reply or conversion events stop protected runs before their next outbound action.
- **SC-005**: Retrying an action or restarting execution creates zero duplicate outbound actions for the same idempotency key.
- **SC-006**: Every stopped or failed run exposes a readable reason and current-step history.

## Assumptions and Scope

- The first release is a builder and execution foundation; external channel delivery adapters may initially be mocked or delegated to existing connectors.
- Sequence Builder is a child page of Knowledge for navigation, but sequence data belongs to CRM automation rather than knowledge-source content.
- The canvas should use the existing no-build static dashboard style; no new frontend dependency is assumed.
- Email/DM/comment actions are opt-in and never run merely because a sequence was saved.

## Out of Scope

- A general-purpose replacement for the internal Graph workflow engine.
- Bulk autonomous outreach without an explicit active sequence and lead enrollment.
- New social platform OAuth flows beyond the connectors already available.
- Visual analytics or a campaign reporting suite beyond sequence activity/history.
