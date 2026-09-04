"""User-management tools for authenticated dashboard conversations."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable

from tini.ops import auth
from tini.tools.registry import Tool


def make_tools(conn: sqlite3.Connection, actor_id: Callable[[], int | None]) -> list[Tool]:
    """Build user tools with a request-scoped actor getter.

    The actor is deliberately plumbing rather than a model argument: the model
    can choose a target user, but it can never impersonate the caller.
    """
    def actor() -> int | None:
        return actor_id()

    def require_actor() -> int:
        current = actor()
        if current is None:
            raise PermissionError("user management requires an authenticated dashboard user")
        return current

    def list_users() -> str:
        require_actor()
        rows = auth.users(conn)
        if not rows:
            return "No active users found in auth_users."
        return "\n".join(
            f"{row['username']} — role: {row['role']} (role_id={row['role_id']}) — "
            f"{'active' if row['active'] else 'disabled'}"
            for row in rows
        )

    def count_users() -> str:
        require_actor()
        return f"There are {auth.active_user_count(conn)} active user(s) in auth_users."

    def create_user(username: str, password: str, role_id: int) -> str:
        result = auth.create_user(conn, username, password, role_id, actor_id=require_actor())
        if result.get("error"):
            return f"Could not create user: {result['error']}"
        return f"Created user '{result['username']}' with role '{result['role']}' in auth_users."

    def update_user_role(user_id: int, role_id: int) -> str:
        result = auth.update_user_role(conn, user_id, role_id, actor_id=require_actor())
        if result.get("error"):
            return f"Could not update user role: {result['error']}"
        return f"Updated '{result['username']}' to role '{result['role']}' in auth_users."

    def delete_user(user_id: int) -> str:
        result = auth.delete_user(conn, user_id, actor_id=require_actor())
        if result.get("error"):
            return f"Could not disable user: {result['error']}"
        return f"Disabled user '{result['username']}' (soft delete: active=0)."

    return [
        Tool("list_users", "List active and disabled users without exposing password data.",
             {"type": "object", "properties": {}, "additionalProperties": False}, list_users),
        Tool("count_users", "Count active users from the live auth database.",
             {"type": "object", "properties": {}, "additionalProperties": False}, count_users),
        Tool("create_user", "Create a user with a supplied password and existing role id.",
             {"type": "object", "properties": {
                 "username": {"type": "string", "minLength": 3},
                 "password": {"type": "string", "minLength": 12},
                 "role_id": {"type": "integer", "minimum": 1},
             }, "required": ["username", "password", "role_id"], "additionalProperties": False}, create_user),
        Tool("update_user_role", "Change an active user's role.",
             {"type": "object", "properties": {
                 "user_id": {"type": "integer", "minimum": 1},
                 "role_id": {"type": "integer", "minimum": 1},
             }, "required": ["user_id", "role_id"], "additionalProperties": False}, update_user_role),
        Tool("delete_user", "Disable a user without deleting its audit or chat history.",
             {"type": "object", "properties": {
                 "user_id": {"type": "integer", "minimum": 1},
             }, "required": ["user_id"], "additionalProperties": False}, delete_user),
    ]
