# Implementation Plan: Knowledge Group Access

## Summary

Add administrator-managed knowledge groups and role-to-group visibility grants. The implementation will extend the existing SQLite knowledge/auth model, centralize visibility checks so every dashboard and retrieval path uses the same rule, and add group administration plus role grant controls to the existing dashboard. Existing table/map source views will consume the filtered API payload without changing their presentation contract.

## Constitution Check

| Principle | Assessment |
|---|---|
| Keep the core legible | PASS: group access is isolated in the existing knowledge/auth boundaries. |
| Prefer existing abstractions | PASS: reuse `auth.has`, `KnowledgeStore`, dashboard routes, and deterministic evals. |
| No new default dependency | PASS: SQLite, stdlib, and existing dashboard assets only. |
| Fail safely | PASS: server-side deny-by-default checks prevent content leakage. |
| Test deterministic behavior | PASS: migration, grants, API filtering, and retrieval exclusion receive deterministic coverage. |

## Project Structure

```text
tini/db.py
tini/ops/auth.py
tini/memory/knowledge/store.py
tini/memory/knowledge/search.py
tini/ops/dashboard.py
tini/ops/static/js/auth.js
tini/ops/static/js/views.js
evals/deterministic/test_knowledge_sources.py
```

**Structure Decision**: Keep group CRUD in the knowledge store, role grant persistence in the auth boundary, and one visibility helper shared by dashboard and retrieval code.

## Phase 0: Research

The current schema already has optional `knowledge_sources.group_id` and group CRUD methods, but no group-management UI or delete endpoint. Roles currently store global permissions as a comma-separated list, and the dashboard only applies `memory.read`/`memory.write` to the entire knowledge namespace. The plan therefore adds a normalized role-group association and makes visibility a server-side query concern rather than a frontend filter.

## Phase 1: Design

Use a stable role-group join table with a migration that grants existing roles access to all current groups, preserving behavior. Administrators bypass group filtering through `admin.roles`; ungrouped sources retain current visibility. New groups start with no non-admin grants and must be explicitly assigned.

The shared visibility boundary should accept the signed-in user and either return visible group IDs or express an SQL predicate. Every source list/detail/mutation and `search_sources` call must use it, so a UI cannot bypass access by calling a deeper endpoint.

## Risks and Mitigations

- Retrieval paths may not have a dashboard user object; pass the authenticated role identity into retrieval context or resolve it at the existing memory boundary before searching.
- Migration defaults can accidentally hide existing content; seed grants for existing roles and add a regression test before changing query behavior.
- Group deletion can leave dangling grants; delete grants transactionally with the group and leave sources ungrouped.
