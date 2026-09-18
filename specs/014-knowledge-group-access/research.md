# Research: Knowledge Group Access

## Decision: Normalize role-to-group grants

**Rationale**: Roles currently store broad permissions as a string, while group access is a many-to-many relationship. A join table keeps group IDs stable and avoids encoding an unbounded list into role permissions.

**Alternatives considered**: Add one permission key per group to `auth_roles.permissions`; rejected because renaming/deleting groups would require rewriting role permission strings and would make permission discovery brittle.

## Decision: Enforce visibility at the server and retrieval boundary

**Rationale**: Filtering only the table/map response would leave source detail, search, and agent retrieval exposed. A shared visibility helper keeps all access paths consistent.

**Alternatives considered**: Hide groups in JavaScript; rejected because browser-side filtering is not an authorization boundary.

## Decision: Preserve existing access during migration

**Rationale**: Existing roles already use `memory.read` to access knowledge. Granting current groups during migration avoids a silent behavior regression while allowing new groups to require explicit assignment.

**Alternatives considered**: Default every role to zero groups; rejected because it would unexpectedly remove access for existing users.

## Decision: Use Google Drive as an external source provider

**Rationale**: The current knowledge base already owns versioning, expiry, preparation, FTS, citations, and role/group filtering. A Drive connector should fetch/export source content into that lifecycle rather than scrape or depend on NotebookLM's UI. The optional `gcal` dependency already provides the Google OAuth/client libraries.

**Alternatives considered**: Read NotebookLM's private browser state; rejected because it is brittle, not a stable integration boundary, and would make Tini depend on a consumer UI rather than the original document source.

## Connector boundary

The connector stores Drive file identity and revision metadata on `knowledge_sources`, skips unchanged revisions, creates a pending local version for changed revisions, and promotes it only after preparation succeeds. OAuth and sync scheduling are separate concerns from the local knowledge lifecycle.
