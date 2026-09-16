# Knowledge Group Access Contract

## Administrator group management

- `GET /api/knowledge/groups` returns groups visible to the administrator and their source counts.
- `POST /api/knowledge/groups` creates a group from `name` and optional `description`.
- `PUT /api/knowledge/groups/{group_id}` updates `name` and `description`.
- `DELETE /api/knowledge/groups/{group_id}` removes the group and ungroups its sources.

All group-management mutations require `admin.roles`.

## Role group grants

- `GET /api/roles` returns each role's global permissions and group grants.
- `POST /api/roles` accepts the role's group IDs alongside its existing permissions and replaces that role's grants transactionally.

Group access is additionally constrained by the existing `memory.read` or `memory.write` permission for the operation.

## Visibility contract

Knowledge source list, source detail, direct search, source mutations, and agent retrieval return or use only sources visible to the signed-in role. Denied resources use the existing generic permission response and do not disclose group metadata.
