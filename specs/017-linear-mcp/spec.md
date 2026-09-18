# Feature Specification: Linear MCP Connection

**Feature Branch**: `017-linear-mcp`
**Created**: 2026-09-17
**Status**: Draft
**Input**: User request: "connect mcp với linear"

## User Scenarios & Testing

### User Story 1 - Connect Linear with Safe Writes (Priority: P1)

As a Tini user, I want to connect Linear through MCP so that Tini can read my workspace and create requested tasks without storing credentials in the repository.

**Independent Test**: Configure the Linear MCP server, complete Linear authentication, start Tini, and verify that Linear tools appear in the registry while a disconnected or failed server does not prevent Tini from starting.

**Acceptance Scenarios**:

1. **Given** the user has installed the optional MCP dependency and configured Linear, **When** Tini starts, **Then** the Linear MCP server is discovered through the existing MCP bridge.
2. **Given** the user has not authenticated Linear, **When** the server starts, **Then** Tini reports the connection failure clearly and continues running without Linear tools.
3. **Given** Linear is connected, **When** the user inspects available tools, **Then** Linear tools are namespaced and distinguishable from native tools.
4. **Given** the user asks Tini to create a Linear task, **When** Tini has shown the proposed title, team, project, owner, priority, and description and the user confirms, **Then** Tini may call the Linear write tool.
5. **Given** the user has not confirmed a proposed task, **When** Tini receives a request that could create or update Linear data, **Then** it does not call a write tool.

### User Story 2 - Answer Open Commitment Queries (Priority: P1)

As a user, I want Tini to find open Linear work items and their owners so that I can ask, "Which commitments from Monday's leadership sync are still open - and who owns them?"

**Independent Test**: Seed or connect a Linear workspace containing leadership-sync issues with owners and mixed statuses, ask the query, and verify that only open items are returned with owner and evidence fields.

**Acceptance Scenarios**:

1. **Given** Linear contains issues tagged, titled, or commented with leadership-sync context, **When** the user asks about Monday's commitments, **Then** Tini searches relevant Linear objects and resolves Monday to an explicit calendar date.
2. **Given** matching issues have completed, canceled, and open statuses, **When** Tini answers, **Then** completed and canceled items are excluded from the open commitments list.
3. **Given** an open issue has an assignee, **When** Tini answers, **Then** it includes the commitment, owner, current status, and Linear link.
4. **Given** the evidence is ambiguous or an issue has no owner, **When** Tini answers, **Then** it marks the uncertainty instead of inventing an owner or commitment.

## Functional Requirements

- **FR-001**: The system MUST support configuring Linear's official MCP server through the existing MCP configuration mechanism.
- **FR-002**: The configured Linear connection MUST use the official MCP endpoint with write access only when the user explicitly enables task creation.
- **FR-003**: The system MUST NOT require a Linear token or API key to be committed to source control or checked into `.env.example`.
- **FR-004**: A Linear connection failure MUST be isolated so other Tini tools and the main loop remain available.
- **FR-005**: Linear MCP tools MUST appear with a stable server namespace and be visible in the existing tools catalog.
- **FR-006**: The agent MUST use the current date and an explicit date range when interpreting relative dates such as "Monday".
- **FR-007**: Commitment answers MUST distinguish open work from completed, canceled, or otherwise closed work.
- **FR-008**: Commitment answers MUST include the Linear issue identifier or URL, title, owner when available, and current status.
- **FR-009**: The agent MUST disclose when no reliable leadership-sync evidence or owner is available.
- **FR-010**: The agent MUST require an explicit user confirmation immediately before creating a Linear task; read operations may run without confirmation.
- **FR-011**: The initial write scope MUST be limited to creating a Linear issue; editing, commenting on, or deleting Linear objects is out of scope.

## Key Entities

- **Linear MCP Server**: The configured external MCP server exposing Linear tools.
- **Linear Issue**: A work item with title, identifier, URL, status, assignee, labels, project, and timestamps.
- **Leadership Sync Commitment**: A Linear issue or issue context evidenced as originating from the specified leadership sync.
- **Open Commitment Query**: A user request containing a meeting reference, date interpretation, open-state filter, and owner requirement.

## Success Criteria

- **SC-001**: A user can complete Linear authentication and see Linear tools available in Tini without editing Python code.
- **SC-002**: A failed Linear connection does not prevent Tini from starting or using native tools.
- **SC-003**: For a seeded workspace with unambiguous data, the commitment query returns all and only the open matching issues, including owners and links.
- **SC-004**: The answer explicitly identifies missing ownership or ambiguous evidence rather than presenting guesses as facts.
- **SC-005**: No Linear issue is created when the user has not explicitly confirmed the displayed task proposal.
- **SC-006**: A confirmed task is created with the requested team and owner when those fields are valid, and Tini reports the returned Linear identifier and URL.

## Assumptions and Scope

- Linear's official remote MCP server remains available at its documented endpoint.
- `mcp-remote` is used as a stdio compatibility adapter because Tini's current MCP bridge uses stdio.
- The first release treats Linear issues, comments, labels, projects, and assignees as the evidence sources for commitments.
- Meeting transcripts and calendar notes are not imported by this feature.

## Out of Scope

- Linear edits, comments, deletes, or automatic issue creation without confirmation.
- Importing leadership meeting transcripts from calendars, documents, or recording systems.
- General-purpose cross-source commitment extraction.
- Storing Linear credentials in Tini's database or repository.