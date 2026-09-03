"""DETERMINISTIC EVAL — local login, roles and capability filtering."""

from pathlib import Path

from tini.db import connect
from tini.ops import auth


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
    assert auth.save_role(conn, viewer["id"], "Viewer", "read only", ["admin.roles", "unknown"])["ok"]
    saved = next(role for role in auth.roles(conn) if role["id"] == viewer["id"])
    assert "admin.roles" in saved["permissions"]
    assert "unknown" not in saved["permissions"]
    assert admin