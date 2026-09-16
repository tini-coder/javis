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
