"""DETERMINISTIC EVAL — local login, roles and capability filtering."""

from pathlib import Path

from tini.db import connect
from tini.ops import auth
from tini.tools import user_management
from tini.tools.registry import ToolRegistry


def test_first_admin_and_login(tmp_path: Path):
    conn = connect(tmp_path)
    assert auth.setup_admin(conn, "admin", "a" * 12)
    token, user = auth.login(conn, "admin", "a" * 12)
    assert token and user["role"] == "Administrator"
    assert auth.has(user, "admin.roles")
    assert auth.login(conn, "admin", "wrong-password")[0] is None


def test_role_permissions_are_whitelisted_and_users_can_be_provisioned(tmp_path: Path):
    conn = connect(tmp_path)
    admin = auth.setup_admin(conn, "admin", "a" * 12)
    viewer = next(role for role in auth.roles(conn) if role["name"] == "Viewer")
    assert auth.create_user(conn, "reader", "b" * 12, viewer["id"])["ok"]
    _, reader = auth.login(conn, "reader", "b" * 12)
    assert not auth.has(reader, "admin.roles")
    administrator = next(role for role in auth.roles(conn) if role["name"] == "Administrator")
    assert auth.update_user_role(conn, reader["id"], administrator["id"])["ok"]
    _, promoted = auth.login(conn, "reader", "b" * 12)
    assert auth.has(promoted, "admin.roles")
    assert auth.save_role(conn, viewer["id"], "Viewer", "read only", ["admin.roles", "unknown"])["ok"]
    saved = next(role for role in auth.roles(conn) if role["id"] == viewer["id"])
    assert "admin.roles" in saved["permissions"]
    assert "unknown" not in saved["permissions"]
    assert admin


def test_delete_user_is_soft_and_cannot_remove_last_admin(tmp_path: Path):
    conn = connect(tmp_path)
    admin = auth.setup_admin(conn, "admin", "a" * 12)
    assert auth.delete_user(conn, admin["id"], actor_id=admin["id"])["error"]
    assert auth.create_user(conn, "reader", "b" * 12, 3, actor_id=admin["id"])["ok"]
    reader = next(user for user in auth.users(conn) if user["username"] == "reader")
    assert auth.delete_user(conn, reader["id"], actor_id=admin["id"])["ok"]
    assert conn.execute("SELECT active FROM auth_users WHERE id=?", (reader["id"],)).fetchone()[0] == 0
    assert conn.execute("SELECT action FROM auth_audit_log WHERE target_user_id=? ORDER BY id DESC", (reader["id"],)).fetchone()[0] == "delete_user"


def test_user_tools_are_live_and_filtered_by_role(tmp_path: Path):
    conn = connect(tmp_path)
    admin = auth.setup_admin(conn, "admin", "a" * 12)
    registry = ToolRegistry()
    registry.actor_id = admin["id"]
    for tool in user_management.make_tools(conn, lambda: registry.actor_id):
        registry.register(tool)
    registry.permissions = {"users.read"}
    assert registry.schemas()
    assert "Permission denied" in registry.execute("create_user", {})
    assert "There are 1 active user(s)" in registry.execute("count_users", {})
    assert "password_hash" not in registry.execute("list_users", {})