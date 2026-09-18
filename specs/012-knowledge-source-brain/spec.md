# Feature Specification: Knowledge Source Brain

**Feature Branch**: `012-knowledge-source-brain`

**Created**: 2026-09-16

**Status**: Draft

**Input**: User description: "build chức năng nguồn tri thức (tức brain cho app)"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Add and Organize Knowledge Sources (Priority: P1)

As an app owner, I want to add knowledge sources and organize them into recognizable groups so that the app has a dependable body of information to use when helping me.

**Why this priority**: Without a way to establish and maintain knowledge sources, the app cannot provide a useful knowledge layer beyond the current conversation and existing memory.

**Independent Test**: Add a source with a title and content, confirm it appears in the knowledge source list, and reopen it to verify that its content and metadata are preserved.

**Acceptance Scenarios**:

1. **Given** the user has access to the knowledge area, **When** they add a source with a title and content, **Then** the source appears in the source list with its title, type, status, and last updated time.
2. **Given** multiple sources exist, **When** the user assigns or changes a group, **Then** the source list reflects the new group without changing the source content.
3. **Given** a source is missing required information, **When** the user tries to save it, **Then** the app explains what is missing and does not create an incomplete source.

### User Story 2 - Prepare and Maintain Source Knowledge (Priority: P1)

As an app owner, I want the app to prepare source content for searching and let me refresh or disable a source so that answers are based on current, intentional knowledge.

**Why this priority**: Source content must be usable and maintainable; stale, failed, or disabled sources should not silently influence answers.

**Independent Test**: Add a source, wait for it to become available for search, edit its content, refresh it, and verify that the source status and searchable content reflect the latest version.

**Acceptance Scenarios**:

1. **Given** a valid source has been saved, **When** the app prepares it for use, **Then** the source receives a visible ready status and can be found by a relevant query.
2. **Given** a source cannot be prepared, **When** preparation finishes, **Then** the source is marked as failed with a human-readable reason and other sources remain usable.
3. **Given** a source is disabled, **When** the agent answers a question, **Then** the disabled source is excluded from knowledge retrieval while remaining available for the user to re-enable.
4. **Given** a ready source has changed, **When** the user refreshes it, **Then** the app replaces the searchable version with the refreshed content and records the new update time.

### User Story 3 - Use Knowledge in Agent Answers (Priority: P1)

As a user, I want the agent to use relevant knowledge sources when answering questions so that responses reflect the information I intentionally provided to the app.

**Why this priority**: The knowledge layer exists to improve answers, not merely to store documents.

**Independent Test**: Add a source containing a distinctive fact, ask the agent a related question, and verify that the answer uses the fact and identifies the supporting source.

**Acceptance Scenarios**:

1. **Given** a ready source contains information relevant to the user's question, **When** the user asks the question, **Then** the answer uses the relevant information and identifies the supporting source.
2. **Given** several sources contain related information, **When** the user asks a question, **Then** the answer prioritizes the most relevant available sources and does not cite disabled sources.
3. **Given** no available source supports the question, **When** the user asks it, **Then** the agent clearly distinguishes missing knowledge from a confident sourced answer and does not invent a source.
4. **Given** the user opens a cited source from an answer, **When** they inspect it, **Then** they can see the source title and the relevant supporting passage or location.

### User Story 4 - Search and Review Knowledge (Priority: P2)

As an app owner, I want to search and inspect the knowledge sources directly so that I can understand what the app knows and correct it when needed.

**Why this priority**: Transparency and correction are necessary for trust in a knowledge-driven assistant.

**Independent Test**: Search for a distinctive phrase, open a result, and verify that the result identifies the source and shows enough surrounding content to assess its relevance.

**Acceptance Scenarios**:

1. **Given** ready sources exist, **When** the user searches for a phrase, **Then** the app returns matching sources or passages with clear titles and relevance context.
2. **Given** a search has no matches, **When** the results are shown, **Then** the app displays an empty state with a useful next action.
3. **Given** a source result is selected, **When** the user opens it, **Then** the app shows its current content, status, group, and update history summary.

### User Story 5 - Import and Refresh Google Drive Documents (Priority: P1)

As an app owner, I want to import a document from Google Drive by its File ID so that Drive documents become versioned Knowledge documents without requiring a Drive Picker.

**Why this priority**: The Drive connector and OAuth flow are already available; a small import flow makes that capability usable from the Knowledge area while keeping the external source under the user's control.

**Independent Test**: Enter a valid Drive File ID, choose an allowed group and optional expiry date, sync it, and verify that a Knowledge document is created. Change the Drive file, sync again, and verify that the same document has a new version rather than a duplicate source.

**Acceptance Scenarios**:

1. **Given** Google Drive is connected, **When** an authorized user submits a valid File ID, **Then** the app imports the file and creates or updates one Knowledge document with its Drive title, origin, group, expiry, and sync status.
2. **Given** the File ID is missing or invalid, **When** the user submits the import form, **Then** the app shows a human-readable validation or Drive error and does not create a partial document.
3. **Given** the user can only access selected Knowledge groups, **When** they import a document, **Then** the group selector and sync request cannot assign the document to an inaccessible group.
4. **Given** an imported Drive file has changed, **When** the user syncs the same File ID again, **Then** the existing Knowledge document receives a new source version and the previous citation/version remains readable.
5. **Given** an imported Drive file has not changed, **When** the user syncs the same File ID again, **Then** the app does not create a duplicate source or unnecessary version.

### Edge Cases

- A source may contain duplicate content; the app should avoid presenting duplicate results as independent knowledge.
- A source may be updated while the agent is answering; the answer should use one consistent source version and show the corresponding source timestamp.
- A source may be empty, unreadable, unsupported, or too large; the app should reject or mark it failed with a specific reason rather than partially indexing it as ready.
- A source may contain conflicting information with another source; the app should expose the conflict or source provenance instead of silently presenting one claim as certain.
- A user may delete or disable a source that was previously cited; existing conversation records should remain readable, while future retrieval excludes the unavailable source.
- A knowledge search or preparation operation may be interrupted; the source should remain in a recoverable state and be retryable without creating duplicate source entries.
- Sensitive source content should only be visible to users who already have permission to access the knowledge area.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The app MUST provide a dedicated knowledge area where authorized users can view, add, edit, group, disable, enable, and remove knowledge sources.
- **FR-002**: The app MUST represent each source with a stable identity, title, source type, group, lifecycle status, created time, updated time, and optional origin reference.
- **FR-003**: The app MUST accept knowledge sources through UTF-8 `.txt` and `.md` upload and through an authorized Google Drive File ID in version 1.
- **FR-004**: The app MUST reject unsupported file types, empty files, non-UTF-8 files, and oversized uploads with a user-readable reason.
- **FR-005**: The app MUST prepare valid source content for knowledge retrieval and show whether each source is pending, ready, failed, disabled, or removed.
- **FR-006**: The app MUST provide a retry action for source preparation failures without creating a duplicate source.
- **FR-007**: The app MUST allow a later source version to replace the searchable version while preserving prior versions for provenance.
- **FR-008**: The app MUST exclude disabled, removed, and failed sources from agent retrieval unless the user explicitly requests source administration or troubleshooting.
- **FR-009**: The app MUST retrieve knowledge relevant to the user's question from available ready sources when relevant knowledge exists.
- **FR-010**: The app MUST include source provenance in knowledge-supported answers, including the source title and enough location or passage context for the user to verify the claim.
- **FR-011**: The app MUST distinguish sourced knowledge from the agent's general reasoning and MUST say when no available source supports an answer.
- **FR-012**: The app MUST provide direct knowledge search with result context and a path to inspect the source that produced each result.
- **FR-013**: The app MUST preserve a readable record of source status changes and update times for user review.
- **FR-014**: The app MUST enforce the existing knowledge-area permissions for viewing and modifying source content.
- **FR-015**: The app MUST keep source preparation and retrieval failures isolated so that one invalid source does not prevent other ready sources from being used.
- **FR-016**: The app MUST preserve the provenance of previously generated answers when a source is later disabled or removed.
- **FR-017**: The app MUST provide an authorized Google Drive import flow that accepts a File ID, optional Knowledge group, and optional expiry date.
- **FR-018**: The app MUST use the Drive file's stable identity and revision metadata to update one existing Knowledge document, create a new source version only when the Drive file changed, and avoid duplicate documents on repeated syncs.
- **FR-019**: The app MUST never expose or require a Drive write scope for importing Knowledge documents; imported content is read-only from Drive's perspective.

### Key Entities

- **Knowledge Source**: User-provided information available to the app, including title, type, content or origin, group, lifecycle status, and timestamps.
- **Source Version**: A preserved revision of a knowledge source, used to connect an answer to the exact content available when it was generated.
- **Knowledge Group**: A user-defined collection for organizing sources by topic, project, customer, or other meaningful context.
- **Knowledge Result**: A matching passage or source reference returned for a user query, including relevance context and provenance.
- **Knowledge Citation**: A source reference attached to an agent answer so the user can inspect the supporting source and version.
- **Source Preparation Run**: A record of an attempt to make a source available for retrieval, including status, completion time, and failure reason when applicable.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An authorized user can add a valid knowledge source and find it in the knowledge area in under 2 minutes.
- **SC-002**: At least 90% of valid source additions become searchable without manual intervention within 60 seconds under normal operating conditions.
- **SC-003**: For a question covered by an available source, at least 90% of acceptance-test answers include the correct supporting source and relevant passage.
- **SC-004**: 100% of knowledge-supported answers expose enough provenance for a user to identify the source used.
- **SC-005**: A user can find and open a relevant source result in under 10 seconds for a known phrase.
- **SC-006**: A failed or disabled source contributes to 0 future retrieval results until it is successfully re-enabled or refreshed.
- **SC-007**: In usability testing, at least 90% of users can distinguish a sourced answer from an unsupported answer on the first attempt.
- **SC-008**: Updating or disabling a source does not make previously recorded answer citations unreadable.

## Assumptions

- The primary users are authenticated app owners or operators who are already allowed to use the app's knowledge and memory surfaces.
- Version 1 supports UTF-8 `.txt` and `.md` uploads plus explicitly requested Google Drive imports by File ID; pasted text, automatic crawling of arbitrary websites, Drive Picker integration, and broad external connector discovery are outside this scope.
- Google Drive OAuth has already been connected before import; this feature does not redesign consent or token management.
- The app remains local-first and should not require sending source content to an external service by default.
- Existing authentication, authorization, conversation, and memory concepts are reused rather than replaced.
- Source preparation may take time, so the user can leave the knowledge area and return to see the final status.
- The initial release favors trustworthy provenance and graceful failure over answering every question from incomplete or conflicting material.

## Out of Scope

- Autonomous web-wide research or continuous discovery of sources without user approval.
- Training or fine-tuning a model on the user's source content.
- Replacing the existing conversational memory system, calendar, CRM, or operational data stores.
- Collaborative editing workflows across separate organizations or tenants.
- Selecting files through the Google Drive Picker instead of entering a File ID.
