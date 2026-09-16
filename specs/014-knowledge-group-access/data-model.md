# Data Model: Knowledge Group Access

## Role-group grant

Add a normalized association with:

- `role_id`: existing auth role identity.
- `group_id`: existing knowledge group identity.
- unique `(role_id, group_id)` constraint.
- creation/update metadata only if it matches existing audit conventions.

The association means the role may view sources assigned to that group. Administrators with `admin.roles` bypass the association. Ungrouped sources remain visible under the existing `memory.read` rule.

## Lifecycle rules

- Creating a group does not automatically grant it to non-administrator roles.
- Editing a group preserves its identity and all source relationships.
- Removing a group deletes its grants and sets its sources' `group_id` to `NULL` in one transaction.
- Existing roles receive grants for groups that exist when the migration runs.
- A source can belong to zero or one group, matching the current schema.
