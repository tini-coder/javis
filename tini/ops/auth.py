"""Local dashboard authentication and role-based access control."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from http.cookies import SimpleCookie

from tini import tenancy

SESSION_COOKIE = "tini_session"
SESSION_TTL = 12 * 60 * 60

PERMISSIONS: dict[str, str] = {
    "chat.use": "Use the assistant",
    "memory.read": "Read memory",
    "memory.write": "Edit memory and skills",
    "tools.calendar.read": "Read calendar",
    "tools.calendar.write": "Create calendar events",
    "tools.notes.write": "Save notes",
    "tools.messages.write": "Draft messages",
    "tools.web.use": "Search the web",
    "tools.apple.use": "Use Apple tools",
    "tools.github.read": "Read GitHub",
    "tools.experimental.use": "Use experimental tools",
    "settings.read": "Read settings",
    "settings.write": "Change settings and integrations",
    "admin.roles": "Manage users, roles and permissions",
    "users.read": "List and count users",
    "users.create": "Create users",
    "users.update_role": "Change user roles",
    "users.delete": "Disable users",
    "feedback.read": "View feedback reports and analytics",
    "feedback.write": "Submit feedback on agent responses",
    "records.read": "Read records in connected systems",
    "records.write": "Create records in connected systems",
}

TOOL_PERMISSIONS: dict[str, str] = {
    "create_event": "tools.calendar.write",
    "list_events": "tools.calendar.read",
    "save_note": "tools.notes.write",
    "send_message": "tools.messages.write",
    "search_web": "tools.web.use",
    "read_apple_calendar": "tools.apple.use",
    "read_apple_mail": "tools.apple.use",
    "read_gmail_today": "tools.apple.use",
    "create_reminder": "tools.apple.use",
    "create_note": "tools.apple.use",
    "gh_read": "tools.github.read",
    "delegate_task": "tools.experimental.use",
    "list_users": "users.read",
    "count_users": "users.read",
    "create_user": "users.create",
    "update_user_role": "users.update_role",
    "delete_user": "users.delete",
    "list_record_objects": "records.read",
    "find_records": "records.read",
    "draft_records": "records.write",
    "commit_records": "records.write",
    "recall_actions": "memory.read",   # the action log spans every user's turns
}

# token -> (user id, expiry, tenant). User ids are per-tenant (each tenant has its
# own state.db), so a token is only valid in the tenant that issued it: acme's
# user 1 is not globex's user 1.
_sessions: dict[str, tuple[int, float, str | None]] = {}
_session_lock = threading.Lock()


def permission_for_tool(name: str) -> str | None:
    if name in TOOL_PERMISSIONS:
        return TOOL_PERMISSIONS[name]
    return "tools.experimental.use" if name.startswith(("browser_", "mcp_")) else None


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return f"pbkdf2_sha256$310000${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt, digest = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(actual.hex(), digest)
    except (ValueError, TypeError):
        return False


def cookie_session(headers) -> str | None:
    cookie = SimpleCookie()
    cookie.load(headers.get("Cookie", ""))
    morsel = cookie.get(SESSION_COOKIE)
    return morsel.value if morsel else None


def current_user(conn, token: str | None) -> dict | None:
    if not token:
        return None
    with _session_lock:
        session = _sessions.get(token)
        if not session:
            return None
        user_id, expires, tenant = session
        if expires <= time.time():
            _sessions.pop(token, None)
            return None
        if tenant != tenancy.current():
            return None
    row = conn.execute(
        "SELECT u.id, u.username, u.role_id, r.name AS role, r.permissions "
        "FROM auth_users u JOIN auth_roles r ON r.id=u.role_id "
        "WHERE u.id=? AND u.active=1", (user_id,)
    ).fetchone()
    if not row:
        return None
    return {**dict(row), "permissions": set(filter(None, (row["permissions"] or "").split(",")))}


def login(conn, username: str, password: str) -> tuple[str | None, dict | None]:
    row = conn.execute(
        "SELECT id, password_hash FROM auth_users WHERE username=? AND active=1", (username,)
    ).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        return None, None
    token = secrets.token_urlsafe(32)
    with _session_lock:
        _sessions[token] = (row["id"], time.time() + SESSION_TTL, tenancy.current())
    return token, current_user(conn, token)


def logout(token: str | None) -> None:
    if token:
        with _session_lock:
            _sessions.pop(token, None)


def user_count(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM auth_users").fetchone()[0]


def setup_admin(conn, username: str, password: str) -> dict | None:
    if user_count(conn) or len(username.strip()) < 3 or len(password) < 12:
        return None
    role = conn.execute("SELECT id FROM auth_roles WHERE name='Administrator'").fetchone()
    conn.execute(
        "INSERT INTO auth_users(username,password_hash,role_id) VALUES(?,?,?)",
        (username.strip(), hash_password(password), role[0]),
    )
    conn.commit()
    return login(conn, username.strip(), password)[1]


def has(user: dict | None, permission: str) -> bool:
    return bool(user and permission in user["permissions"])


def public_user(user: dict | None) -> dict | None:
    if not user:
        return None
    return {"username": user["username"], "role": user["role"],
            "permissions": sorted(user["permissions"])}


def roles(conn) -> list[dict]:
    result = [dict(row) for row in conn.execute(
        "SELECT id,name,description,permissions FROM auth_roles ORDER BY name"
    ).fetchall()]
    for role in result:
        role["group_ids"] = [row[0] for row in conn.execute(
            "SELECT group_id FROM auth_role_knowledge_groups WHERE role_id=? ORDER BY group_id",
            (role["id"],),
        ).fetchall()]
    return result


def save_role(conn, role_id: int | None, name: str, description: str,
              permissions: list[str], group_ids: list[str] | None = None) -> dict:
    clean = sorted(set(permissions) & PERMISSIONS.keys())
    group_ids = sorted(set(group_ids or []))
    valid_groups = {row[0] for row in conn.execute("SELECT id FROM knowledge_groups").fetchall()}
    group_ids = [group_id for group_id in group_ids if group_id in valid_groups]
    if role_id:
        conn.execute("UPDATE auth_roles SET name=?,description=?,permissions=? WHERE id=?",
                     (name.strip(), description.strip(), ",".join(clean), role_id))
    else:
        cursor = conn.execute("INSERT INTO auth_roles(name,description,permissions) VALUES(?,?,?)",
                     (name.strip(), description.strip(), ",".join(clean)))
        role_id = cursor.lastrowid
    conn.execute("DELETE FROM auth_role_knowledge_groups WHERE role_id=?", (role_id,))
    conn.executemany(
        "INSERT INTO auth_role_knowledge_groups(role_id, group_id) VALUES (?, ?)",
        [(role_id, group_id) for group_id in group_ids],
    )
    conn.commit()
    return {"ok": True}


def visible_group_ids(conn, user: dict | None) -> set[str] | None:
    """Return allowed group IDs, or None when the user can see every group."""
    if has(user, "admin.roles"):
        return None
    if not user or not has(user, "memory.read"):
        return set()
    return {row[0] for row in conn.execute(
        "SELECT group_id FROM auth_role_knowledge_groups WHERE role_id=?",
        (user["role_id"],),
    ).fetchall()}


def _audit(conn, actor_id: int | None, action: str, target_id: int | None, result: str) -> None:
    conn.execute(
        "INSERT INTO auth_audit_log(actor_id,action,target_user_id,result) VALUES(?,?,?,?)",
        (actor_id, action, target_id, result[:500]),
    )


def active_user_count(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM auth_users WHERE active=1").fetchone()[0]


def users(conn) -> list[dict]:
    return [dict(row) for row in conn.execute(
        "SELECT u.id,u.username,u.active,u.role_id,r.name AS role FROM auth_users u "
        "JOIN auth_roles r ON r.id=u.role_id ORDER BY u.username"
    ).fetchall()]


def create_user(conn, username: str, password: str, role_id: int, actor_id: int | None = None) -> dict:
    if len(username.strip()) < 3 or len(password) < 12:
        return {"error": "username must be at least 3 characters and password at least 12 characters"}
    role = conn.execute("SELECT id,name FROM auth_roles WHERE id=?", (role_id,)).fetchone()
    if not role:
        return {"error": "unknown role"}
    try:
        cur = conn.execute("INSERT INTO auth_users(username,password_hash,role_id) VALUES(?,?,?)",
                   (username.strip(), hash_password(password), role_id))
        _audit(conn, actor_id, "create_user", cur.lastrowid, f"created role={role['name']}")
        conn.commit()
    except Exception as exc:
        return {"error": str(exc)}
    return {"ok": True, "username": username.strip(), "role": role["name"]}


def update_user_role(conn, user_id: int, role_id: int, actor_id: int | None = None) -> dict:
    role = conn.execute("SELECT id,name FROM auth_roles WHERE id=?", (role_id,)).fetchone()
    if not role:
        return {"error": "unknown role"}
    user = conn.execute("SELECT id,username FROM auth_users WHERE id=? AND active=1", (user_id,)).fetchone()
    if not user:
        return {"error": "unknown active user"}
    conn.execute("UPDATE auth_users SET role_id=? WHERE id=?", (role_id, user_id))
    _audit(conn, actor_id, "update_user_role", user_id, f"role={role['name']}")
    conn.commit()
    return {"ok": True, "username": user["username"], "role": role["name"]}


def delete_user(conn, user_id: int, actor_id: int | None = None) -> dict:
    user = conn.execute("SELECT id,username FROM auth_users WHERE id=? AND active=1", (user_id,)).fetchone()
    if not user:
        return {"error": "unknown active user"}
    if actor_id == user_id:
        return {"error": "you cannot disable your own account"}
    admin_role = conn.execute("SELECT id FROM auth_roles WHERE name='Administrator'").fetchone()
    target_role = conn.execute("SELECT role_id FROM auth_users WHERE id=?", (user_id,)).fetchone()[0]
    if admin_role and target_role == admin_role[0] and active_user_count(conn) <= 1:
        return {"error": "cannot disable the last administrator"}
    conn.execute("UPDATE auth_users SET active=0 WHERE id=?", (user_id,))
    _audit(conn, actor_id, "delete_user", user_id, "soft-deleted; active=0")
    conn.commit()
    return {"ok": True, "username": user["username"]}