"""Tenancy — one home per organisation, and nothing crosses between them.

Every test builds two real tenants (acme, globex) under a temp TINI_TENANTS_DIR.
What is pinned: a request finds its tenant from the Host, data and logins stay
in that tenant's state.db, a session cookie only works where it was issued, a
fresh tenant can't be claimed from the web, and the platform's shared .env is
out of a tenant admin's reach.
"""

from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from tini import tenancy
from tini.config import load_settings
from tini.db import connect
from tini.ops import auth

PASSWORDS = {"acme": "acme-password-123", "globex": "globex-password-12"}


@pytest.fixture
def tenants(tmp_path, monkeypatch):
    monkeypatch.setenv("TINI_TENANTS_DIR", str(tmp_path / "tenants"))
    monkeypatch.setenv("TINI_HOME", str(tmp_path / "operator"))
    monkeypatch.delenv("TINI_TENANT_HEADER", raising=False)
    (tmp_path / "operator").mkdir()
    for slug, user in (("acme", "alice"), ("globex", "bob")):
        monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORDS[slug] + "\n"))
        assert tenancy.cli_main(["create", slug, user]) == 0
    return tmp_path / "tenants"


# ── finding the tenant ────────────────────────────────────────────────

@pytest.mark.parametrize("host, expected", [
    ("acme.localhost:9000", "acme"), ("acme.example.com", "acme"), ("ACME.Example.com", "acme"),
    ("localhost:9000", None), ("127.0.0.1:9000", None), ("", None), ("bad_name.example.com", None),
])
def test_resolve_reads_the_first_host_label(host, expected, monkeypatch):
    monkeypatch.delenv("TINI_TENANT_HEADER", raising=False)
    assert tenancy.resolve(host) == expected


def test_the_tenant_header_is_ignored_unless_a_proxy_is_trusted(monkeypatch):
    monkeypatch.delenv("TINI_TENANT_HEADER", raising=False)
    assert tenancy.resolve("acme.localhost", "globex") == "acme"
    monkeypatch.setenv("TINI_TENANT_HEADER", "1")
    assert tenancy.resolve("acme.localhost", "globex") == "globex"


def test_only_existing_tenants_have_a_home(tenants):
    assert tenancy.home_for("acme") == tenants / "acme"
    for bad in ("nope", "../acme", "", "acme/../globex"):
        with pytest.raises(LookupError):
            tenancy.home_for(bad)
    assert tenancy.list_tenants() == ["acme", "globex"]


def test_cli_refuses_bad_names_duplicates_and_short_passwords(tenants, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("long-enough-password\n"))
    assert tenancy.cli_main(["create", "acme", "eve"]) == 1           # exists
    monkeypatch.setattr("sys.stdin", io.StringIO("long-enough-password\n"))
    assert tenancy.cli_main(["create", "../evil", "eve"]) == 1
    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    assert tenancy.cli_main(["create", "initech", "eve"]) == 1
    assert tenancy.list_tenants() == ["acme", "globex"]


# ── data and identity stay home ───────────────────────────────────────

def test_settings_home_follows_the_tenant(tenants):
    with tenancy.use("acme"):
        assert load_settings().home == tenants / "acme"
    with tenancy.use("globex"):
        assert load_settings().home == tenants / "globex"
    assert load_settings().home.name == "operator"


def test_each_tenant_has_its_own_users_and_roles(tenants):
    acme, globex = connect(tenants / "acme"), connect(tenants / "globex")
    assert [r["username"] for r in auth.users(acme)] == ["alice"]
    assert [r["username"] for r in auth.users(globex)] == ["bob"]
    acme.execute("INSERT INTO auth_roles(name, description, permissions) "
                 "VALUES ('Accountant', '', 'records.read')")
    acme.commit()
    assert "Accountant" not in {r["name"] for r in auth.roles(globex)}


def test_a_session_token_only_works_in_the_tenant_that_issued_it(tenants):
    with tenancy.use("acme"):
        conn = connect(load_settings().home)
        token, user = auth.login(conn, "alice", PASSWORDS["acme"])
        assert user["username"] == "alice"
    with tenancy.use("globex"):
        conn = connect(load_settings().home)
        # globex also has a user 1 (bob); acme's token must not log in as him
        assert auth.current_user(conn, token) is None
        assert auth.login(conn, "alice", PASSWORDS["acme"]) == (None, None)
    with tenancy.use("acme"):
        assert auth.current_user(connect(load_settings().home), token)["username"] == "alice"


def test_spawned_work_runs_as_the_tenant_that_started_it(tenants):
    seen = []
    with tenancy.use("acme"):
        tenancy.spawn(lambda: seen.append(load_settings().home.name)).join()
    assert seen == ["acme"]


def test_each_tenant_gets_its_own_agent_and_lock(tenants, monkeypatch):
    from tini.ops import browser_agent

    monkeypatch.setenv("TINI_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key-for-tests")
    monkeypatch.setattr(browser_agent, "_agents", type(browser_agent._agents)())
    monkeypatch.setattr(browser_agent, "_sessions", {})
    with tenancy.use("acme"):
        acme = browser_agent.get_agent()
    with tenancy.use("globex"):
        globex = browser_agent.get_agent()
    assert acme is not globex
    assert acme.settings.home.name == "acme" and globex.settings.home.name == "globex"

    with tenancy.use("acme"), browser_agent.agent_lock:   # acme mid-turn...
        with tenancy.use("globex"):                        # ...never blocks globex
            assert browser_agent._lock_for("globex").acquire(blocking=False)
            browser_agent._lock_for("globex").release()
        assert not browser_agent._lock_for("acme").acquire(blocking=False)
    acme.close(), globex.close()


def test_idle_agents_beyond_the_limit_are_closed(tenants, monkeypatch):
    from tini.ops import browser_agent

    monkeypatch.setenv("TINI_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key-for-tests")
    monkeypatch.setenv("TINI_TENANT_AGENTS", "1")
    monkeypatch.setattr(browser_agent, "_agents", type(browser_agent._agents)())
    monkeypatch.setattr(browser_agent, "_sessions", {})
    with tenancy.use("acme"):
        browser_agent.get_agent()
    with tenancy.use("globex"):
        browser_agent.get_agent()
    assert list(browser_agent._agents) == ["globex"]


# ── the dashboard, over real HTTP ─────────────────────────────────────

@pytest.fixture
def server(tenants):
    from tini.ops.dashboard import Handler

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def call(base, tenant, path, body=None, cookie=""):
    request = urllib.request.Request(
        base + path, data=json.dumps(body).encode() if body is not None else None,
        headers={"Host": f"{tenant}.localhost", "Cookie": cookie})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read() or b"{}"), response.headers
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}"), exc.headers


def login(base, tenant, username):
    status, _, headers = call(base, tenant, "/api/auth", {
        "action": "login", "username": username, "password": PASSWORDS[tenant]})
    assert status == 200
    return headers["Set-Cookie"].split(";", 1)[0]


def test_unknown_tenants_get_nothing(server):
    assert call(server, "nope", "/api/data")[0] == 404
    status, body, _ = call(server, "nope", "/api/auth", {"action": "login"})
    assert (status, body["error"]) == (404, "unknown_tenant")


def test_a_fresh_tenant_cannot_be_claimed_from_the_web(server, tenants):
    tenancy.create("initech")
    status, body, _ = call(server, "initech", "/api/auth", {
        "action": "setup", "username": "mallory", "password": "x" * 16})
    assert status == 403 and "tini tenant create" in body["error"]
    assert auth.user_count(connect(tenants / "initech")) == 0


def test_cookies_do_not_travel_between_tenants(server):
    cookie = login(server, "acme", "alice")
    assert call(server, "acme", "/api/data", cookie=cookie)[0] == 200
    assert call(server, "globex", "/api/data", cookie=cookie)[0] == 401


def test_dashboard_data_comes_from_the_requesting_tenant(server, tenants):
    cookie = login(server, "acme", "alice")
    _, data, _ = call(server, "acme", "/api/data", cookie=cookie)
    assert data["db"]["path"] == str(tenants / "acme" / "state.db")


@pytest.mark.parametrize("path", ["/api/settings", "/api/providers", "/api/connections",
                                  "/api/connections/test", "/api/pin", "/api/crm/gmail/connect"])
def test_tenant_admins_cannot_touch_the_platform_env(server, path):
    cookie = login(server, "acme", "alice")
    status, body, _ = call(server, "acme", path, {}, cookie=cookie)
    assert (status, body["error"]) == (403, "platform_only")


def test_the_cli_reads_tini_tenants_dir_from_dotenv(tmp_path):
    """`tini tenant ...` must see a TINI_TENANTS_DIR that is only in .env."""
    import os
    import subprocess
    import sys

    (tmp_path / ".env").write_text(f"TINI_TENANTS_DIR={tmp_path / 'tenants'}\n")
    env = {k: v for k, v in os.environ.items() if k != "TINI_TENANTS_DIR"}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2])
    result = subprocess.run([sys.executable, "-m", "tini", "tenant", "list"], cwd=tmp_path,
                            env=env, capture_output=True, text=True, timeout=60, check=False)
    assert "Tenancy is off" not in result.stdout
    assert result.returncode == 0


def test_a_relative_tenants_dir_becomes_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TINI_TENANTS_DIR", "tenants")
    assert tenancy.tenants_dir() == tmp_path.resolve() / "tenants"


def test_an_unwritable_tenants_dir_is_a_message_not_a_traceback(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TINI_TENANTS_DIR", "/srv/tini/tenants")
    monkeypatch.setattr("sys.stdin", io.StringIO("long-enough-password\n"))

    def denied(slug):
        raise PermissionError(13, "Permission denied", "/srv/tini")

    monkeypatch.setattr(tenancy, "create", denied)
    assert tenancy.cli_main(["create", "acme", "alice"]) == 1
    assert "permission denied" in capsys.readouterr().out
