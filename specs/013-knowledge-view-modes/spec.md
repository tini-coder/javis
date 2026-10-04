# Feature Specification: Knowledge View Modes

**Feature Branch**: `013-knowledge-view-modes`
**Created**: 2026-09-16
**Status**: Draft
**Input**: User description: "thêm 1 option cho cách thể hiện giống như obsidience. 2 btn có thể switch wa lại giữa 2 cách thể hiện"

## User Scenarios & Testing

### User Story 1 - Switch Knowledge Presentation (Priority: P1)

As an operator, I want to switch the knowledge area between the existing table and an Obsidian-like map so I can scan source relationships and metadata in the way that suits the task.

**Why this priority**: The request is specifically about making the existing knowledge page easier to understand without changing knowledge management behavior.

**Independent Test**: Open `#crm/knowledge`, click each of the two view buttons, and confirm the selected view renders without losing the current search or source actions.

**Acceptance Scenarios**

1. **Given** the knowledge page is open, **When** the user clicks the map button, **Then** grouped sources appear as connected nodes and ungrouped sources remain visible.
2. **Given** the map view is active, **When** the user clicks the table button, **Then** the existing source table returns with the same filtered sources and actions.
3. **Given** a search query is entered, **When** the user switches views, **Then** both views show only matching sources.
4. **Given** a source is pending, ready, failed, or disabled, **When** either view renders it, **Then** its status remains visible and its existing actions remain available.

## Edge Cases

- An empty source list shows a useful empty state in both views.
- Sources without a group appear in an explicit ungrouped area rather than disappearing from the map.
- Long titles and many sources must remain readable without causing nodes or controls to overlap.
- A view switch must not trigger a network request or reset the search query.

## Requirements

### Functional Requirements

- **FR-001**: The knowledge page MUST provide exactly two clearly labeled view controls for switching between the existing table view and the map view.
- **FR-002**: The map view MUST represent every filtered knowledge source and visually associate grouped sources with their group.
- **FR-003**: The map view MUST preserve source status, title, and existing source actions.
- **FR-004**: Switching views MUST preserve the current search query and filtered result set.
- **FR-005**: The two view controls MUST expose which view is currently active and remain usable on narrow screens.

## Success Criteria

### Measurable Outcomes

- **SC-001**: A user can switch between both knowledge presentations in one click each without a page reload.
- **SC-002**: 100% of filtered sources visible in the table are also represented in the map view.
- **SC-003**: Existing source actions remain available for every source in both views.
- **SC-004**: The map view remains readable at desktop and mobile dashboard widths without overlapping source nodes.

## Assumptions

- The map is a visual presentation of existing group/source data, not a new semantic graph or relationship editor.
- The table remains the default view so existing workflows and bookmarks behave predictably.
- Existing backend endpoints and source lifecycle actions are sufficient; no API or schema change is needed.

## Approach

- Keep a small client-side view state in `views.js`, with table as the default and a map renderer grouped by existing knowledge groups.
- Add two accessible toggle buttons to the current filter bar and reuse the same filtered source collection and action handlers.
- Add scoped map/node styles in `style.css`, then validate the existing knowledge tests and a focused static JavaScript syntax check.