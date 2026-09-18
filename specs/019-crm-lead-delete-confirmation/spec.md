# Feature Specification: CRM Lead Hard Delete Confirmation

**Feature Branch**: `feature/crm-lead-delete-confirmation`
**Created**: 2026-09-17
**Status**: Draft
**Input**: "crm/leads lead table mỗi lead có btn trash, click btn trash này thì show popup confirm warning . ok thì hard delete"

## User Scenarios & Testing

### User Story 1 - Confirm and Permanently Delete a Lead (Priority: P1)

As a CRM user, I want each lead row to provide a trash action with a warning confirmation so that I can permanently remove an unwanted lead deliberately.

**Why this priority**: This is the complete requested workflow and must protect against accidental destructive actions.

**Independent Test**: Open `#crm/leads`, click a row's trash button, verify the warning modal, cancel it and confirm the lead remains; repeat and confirm OK removes the lead from the table and database.

**Acceptance Scenarios**

1. **Given** a visible lead row, **When** the user clicks its trash button, **Then** a warning confirmation popup identifies the destructive action and offers Cancel and OK actions.
2. **Given** the confirmation popup is open, **When** the user chooses Cancel or closes the popup, **Then** no delete request is sent and the lead remains visible.
3. **Given** the confirmation popup is open, **When** the user chooses OK, **Then** the selected lead is hard-deleted from persistent storage and removed from the table after a successful response.
4. **Given** deletion fails or the lead no longer exists, **When** the user chooses OK, **Then** the UI keeps the row or refreshes to the authoritative state and shows an error without claiming success.

## Edge Cases

- A lead is deleted elsewhere after the confirmation opens.
- The user clicks trash on multiple rows while a confirmation is already open.
- The lead has related segment data; deleting the lead must not delete the segment itself.
- The filtered list becomes empty after deletion and should render its existing empty state.

## Requirements

### Functional Requirements

- **FR-001**: The lead table MUST render a trash button for every visible lead row.
- **FR-002**: Clicking a trash button MUST open a warning confirmation popup for that specific lead without deleting it immediately.
- **FR-003**: The popup MUST provide a non-destructive cancel/close action and a destructive OK action.
- **FR-004**: The OK action MUST send the selected lead identifier to a protected hard-delete operation.
- **FR-005**: A successful hard delete MUST remove the lead from persistent storage and refresh the visible list and KPI totals.
- **FR-006**: A failed delete MUST leave the UI honest by preserving or reloading the lead and showing an actionable error.
- **FR-007**: The hard-delete operation MUST affect only the selected lead and MUST NOT delete its segment definition or unrelated leads.
- **FR-008**: Automated coverage MUST verify the database deletion, the confirmation flow contract, and the success/error UI behavior.

## Key Entities

- **Lead**: A collected CRM record identified by its database ID and shown as one table row.
- **Delete confirmation**: Temporary UI state holding the selected lead until the user cancels or confirms.
- **Lead collection**: The persisted set of leads used by the table and KPI counters.

## Success Criteria

- **SC-001**: Every visible lead row exposes exactly one trash action that targets that row's lead ID.
- **SC-002**: Canceling confirmation leaves the selected lead count and data unchanged in 100% of covered cases.
- **SC-003**: Confirming deletion removes the selected lead from storage and the table in one successful user flow.
- **SC-004**: Covered failure cases never report a lead as deleted when persistence did not confirm deletion.
- **SC-005**: Existing CRM tests and the focused delete-flow tests pass.

## Assumptions

- "Hard delete" means a direct permanent deletion from the `social_leads` table, not a status change or archive flag.
- The existing CRM modal styling and dashboard permission model are reused.
- The current user who can view CRM leads is authorized to delete them; no new role is introduced.

## Verbatim Constraints

- `crm/leads`
- `btn trash`
- `popup confirm warning`
- `ok`
- `hard delete`
