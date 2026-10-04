# Feature Specification: Knowledge Group Access

**Feature Branch**: `014-knowledge-group-access`
**Created**: 2026-09-16
**Status**: Draft
**Input**: User request: "cần nơi thêm bớt group, mỗi role cần quyền xem của mỗi group"

## User Scenarios & Testing

### User Story 1 - Manage Knowledge Groups (Priority: P1)

As an administrator, I want a place to add, rename, describe, and remove knowledge groups so that sources can be organized around real topics or teams.

**Why this priority**: Group access cannot be configured reliably until groups have a complete management workflow.

**Independent Test**: Create a group, assign a source to it, rename it, and remove it while confirming sources remain valid and become ungrouped when their group is removed.

**Acceptance Scenarios**

1. **Given** an administrator opens knowledge administration, **When** they add a group with a name, **Then** it appears in the group list and can be selected for sources.
2. **Given** a group has sources, **When** the administrator renames or edits its description, **Then** its sources remain attached to the same group identity.
3. **Given** a group has sources, **When** the administrator removes it, **Then** the sources remain available as ungrouped sources and are not deleted.
4. **Given** a non-administrator opens group administration, **When** they request the page or API, **Then** the action is denied.
5. **Given** an administrator is on the Knowledge page, **When** they click `Manage Group` beside `Add source`, **Then** a popup opens with the existing groups, each group's document count, and controls to create, edit, or remove groups.
6. **Given** a group contains one or more documents, **When** the administrator tries to remove it, **Then** the app refuses the deletion and explains that the group must be empty first.

### User Story 2 - Configure Role Group Visibility (Priority: P1)

As an administrator, I want to grant each role access to specific knowledge groups so that users see only the sources relevant to their responsibilities.

**Why this priority**: Group organization has operational value only when access boundaries are enforced consistently.

**Independent Test**: Give Role A access to Group A but not Group B, sign in as users with both roles, and verify that each user sees and searches only the permitted group sources.

**Acceptance Scenarios**

1. **Given** groups and roles exist, **When** an administrator opens role permissions, **Then** each role shows a selectable permission for every group.
2. **Given** a role is granted Group A but not Group B, **When** a user with that role opens knowledge, **Then** Group A sources are visible and Group B sources are absent.
3. **Given** a user searches knowledge, **When** a matching passage belongs to a group the user's role cannot view, **Then** that passage is excluded from search and agent retrieval.
4. **Given** an administrator needs to operate the system, **When** they access knowledge, **Then** they can see and manage all groups regardless of group grants.
5. **Given** an existing role predates group permissions, **When** the migration runs, **Then** its current knowledge access is preserved until an administrator changes its group grants.

### User Story 3 - Preserve Safe Source Workflows (Priority: P2)

As an operator, I want upload, table/map views, status actions, and citations to continue working within my permitted groups so that access control does not make knowledge management fragile.

**Why this priority**: The permission layer must constrain knowledge without breaking the existing source lifecycle.

**Independent Test**: Use a restricted role to upload and prepare a source in an allowed group, switch table/map views, and confirm a source in a denied group cannot be opened or cited.

**Acceptance Scenarios**

1. **Given** a user can write knowledge and view a group, **When** they upload or update a source in that group, **Then** the existing preparation lifecycle remains available.
2. **Given** a user cannot view a source's group, **When** they request its detail or action endpoint, **Then** the request is denied without revealing content.
3. **Given** a previously recorded citation points to a source later hidden from a role, **When** an authorized historical record is displayed, **Then** its provenance remains readable without making the source newly searchable.

### User Story 4 - Sync Google Drive Sources (Priority: P1)

As an operator, I want to sync documents from Google Drive into the knowledge base so that Tini and Gemini Notebook can use the same Drive source without manually re-uploading files.

**Why this priority**: Google Drive is the durable external source of truth for documents that need ongoing updates.

**Independent Test**: Connect Drive with an authorized credential JSON, sync a file by ID, modify the Drive file, sync again, and verify that Tini creates and promotes a new version while preserving its group and expiry settings.

**Acceptance Scenarios**

1. **Given** a valid authorized-user or service-account JSON is supplied, **When** the operator connects Google Drive, **Then** Tini stores the credential locally without exposing it in dashboard responses.
2. **Given** a Drive file is accessible, **When** the operator syncs its file ID, **Then** Tini imports its content and metadata into the existing pending/prepared/current lifecycle.
3. **Given** a Drive file revision has not changed, **When** the operator syncs it again, **Then** Tini does not create a duplicate version.
4. **Given** a Drive file revision has changed, **When** sync preparation succeeds, **Then** the new version becomes current and the previous version remains available for citations.
5. **Given** sync preparation fails, **When** the operator checks the source, **Then** the previous current version remains the version used for new retrieval.

## Edge Cases

- A source with no group remains visible to users with the existing knowledge permission unless an administrator explicitly changes the default policy.
- Deleting a group must not delete sources, versions, passages, or historical citations.
- Removing a role's group grant must affect API reads and agent retrieval immediately, including already-open pages after refresh.
- A group renamed after a citation is recorded must retain a stable identity while showing its current name.
- A role with no explicit group grants must not accidentally receive every group's content after migration.
- A user must not infer denied group names or source metadata from search result counts or error messages.
- A Drive OAuth client JSON without an authorized refresh token must not be treated as an access token.
- A service-account credential can only read Drive files explicitly shared with its service-account email.

## Requirements

### Functional Requirements

- **FR-001**: The app MUST provide an administrator-only interface to list, add, edit, and remove knowledge groups.
- **FR-001a**: The Knowledge page MUST place a `Manage Group` button beside `Add source` and open group management in a popup.
- **FR-001b**: The group popup MUST show the number of documents assigned to each group and provide create/edit controls.
- **FR-002**: Removing a group MUST detach its sources without deleting source content, versions, passages, or citations.
- **FR-002a**: The app MUST reject removal of a group whose document count is greater than zero and MUST leave its sources and grants unchanged.
- **FR-003**: The app MUST allow an administrator to assign or revoke each knowledge group for each role.
- **FR-004**: Group access MUST be enforced server-side for source lists, source details, source mutations, direct knowledge search, and agent retrieval.
- **FR-005**: Administrators with the existing role-management permission MUST retain access to all knowledge groups.
- **FR-006**: Existing roles MUST preserve their current knowledge visibility during migration until group grants are explicitly edited.
- **FR-007**: The knowledge UI MUST show only groups and sources visible to the signed-in user's role while preserving the existing table/map switch and source actions.
- **FR-008**: Unauthorized requests MUST return a generic permission response without leaking denied group or source details.
- **FR-009**: Group names and role grants MUST use stable group and role identities so renaming a group does not invalidate source relationships or citations.
- **FR-010**: Changes to group grants MUST be reflected in subsequent API reads and retrieval operations without requiring a process restart.
- **FR-011**: A knowledge source MUST support an optional expiration date, and expired sources MUST be excluded from new search and retrieval results.
- **FR-012**: A new source version MUST remain pending until preparation succeeds; a failed preparation MUST leave the previously ready version active.
- **FR-013**: The source detail view MUST expose the active version, pending version status, expiration date, and preparation history.
- **FR-014**: Selecting a source's View action MUST open an editable detail popup rather than a browser alert.
- **FR-015**: The source detail popup MUST allow authorized users to edit source metadata/content and remove the source through the existing lifecycle rules.
- **FR-016**: The Knowledge source list MUST open in Map mode by default, while still allowing the user to switch to Table mode.
- **FR-017**: The source detail popup MUST allow authorized users to change the source group and expiration date without changing content.
- **FR-018**: The app MUST support Google Drive as an external source provider without making NotebookLM's private UI or session state an integration dependency.
- **FR-019**: The app MUST store external Drive file identity, URL, MIME type, modified time, revision identity, and last sync time for Drive-backed sources.
- **FR-020**: The app MUST accept an authorized-user token JSON or service-account JSON for Drive connection and MUST reject client-only OAuth configuration as if it were an access token.
- **FR-021**: The app MUST expose an authenticated sync operation by Drive file ID, applying the existing group, role, expiry, version, preparation, and citation rules.
- **FR-022**: A repeated sync of an unchanged Drive revision MUST be idempotent and MUST NOT create a duplicate local version.

## Key Entities

- **Knowledge Group**: A stable organizational boundary with a name, description, timestamps, and sources.
- **Role Group Grant**: An association between one role and one group indicating that users of the role may view that group's sources.
- **Knowledge Source**: An existing source optionally assigned to one group; its lifecycle and versions remain independent of access grants.
- **Historical Citation**: An existing provenance record that remains immutable even when current group visibility changes.
- **Source Validity**: The optional date boundary that determines whether the active source version may be used for new retrieval.
- **External Source Identity**: Provider-specific metadata linking a local source to its Drive file and revision.

## Success Criteria

### Measurable Outcomes

- **SC-001**: An administrator can create or remove a group and assign it to a role in under 60 seconds.
- **SC-002**: In access tests, 100% of denied-group sources are absent from lists, details, searches, and retrieval results.
- **SC-003**: In access tests, 100% of granted-group sources remain available through the existing knowledge workflow.
- **SC-004**: Removing a group leaves 100% of its sources and historical citations readable as ungrouped or historical records.
- **SC-005**: A grant change is effective on the next API request without restarting the dashboard process.
- **SC-006**: 100% of expired sources are excluded from new search and retrieval results while remaining inspectable in administration.
- **SC-007**: A failed new version preparation leaves the last successfully prepared version available for new retrieval.
- **SC-008**: Syncing an unchanged Drive revision creates zero additional local versions.
- **SC-009**: A changed Drive revision becomes searchable only after successful preparation and promotion.

## Assumptions

- `admin.roles` is the administrator capability for group and role-grant management.
- Ungrouped sources preserve the existing `memory.read` visibility by default, because group assignment is optional in the current data model.
- Existing roles retain access to all currently existing groups during migration; newly created groups are explicitly granted by an administrator.
- Group access is view-oriented; write access continues to require `memory.write` plus visibility of the target group.
- Historical citations retain source provenance according to the existing citation model and are not used to broaden future retrieval.
- Expiration is stored at the source level and applies to the active version; changing the expiration date does not create a new content version.
- Google Drive is the external source of truth; Tini stores a local indexed copy for retrieval, permissions, expiry, and citations.

## Out of Scope

- Nested groups, group hierarchies, or multiple groups per source.
- Per-user overrides that bypass the user's role.
- Changing the existing table/map presentation beyond filtering it by visibility.
- New external identity providers or organization/tenant boundaries.
- Automatic scheduled Drive sync and an in-dashboard Drive file picker are deferred until the connector API is stable.
