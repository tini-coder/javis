"""`tini tenant serve`: one child process per organisation behind one proxy.

The children here are a 20-line stand-in dashboard (FAKE_CHILD) that reports
what it was started with, so the tests check the proxy and the process wiring
without booting a full Tini per test.
"""

from __future__ import annotations

import io
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from tini import tenancy
from tini.ops import tenant_server

FAKE_CHILD = r'''
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/stream":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b"data: first\n\n"); self.wfile.flush()
            time.sleep(0.5)
            self.wfile.write(b"data: second\n\n"); self.wfile.flush()
            return
        if self.path == "/die":
            os._exit(3)
        self.reply({"home": os.environ["TINI_HOME"], "cwd": os.getcwd(), "pid": os.getpid(),
                    "host": self.headers["Host"], "path": self.path,
                    "env": {k: os.environ.get(k) for k in ("TELEGRAM_BOT_TOKEN", "ANTHROPIC_API_KEY",
                                                           "TINI_TENANTS_DIR", "PORT")}})
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.reply({"body": body.decode(), "cookie": self.headers.get("Cookie")}, 201)
    def reply(self, data, status=200):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Set-Cookie", "tini_session=x; HttpOnly")
        self.end_headers()
        self.wfile.write(raw)
    def log_message(self, *a): pass

HTTPServer(("127.0.0.1", int(os.environ["TINI_DASHBOARD_PORT"])), H).serve_forever()
'''


@pytest.fixture
def tenants(tmp_path, monkeypatch):
    monkeypatch.setenv("TINI_TENANTS_DIR", str(tmp_path / "tenants"))
    for slug in ("acme", "globex"):
        monkeypatch.setattr("sys.stdin", io.StringIO("long-enough-password\n"))
        assert tenancy.cli_main(["create", slug, "admin"]) == 0
    return tmp_path / "tenants"


@pytest.fixture
def proxy(tenants):
    processes = tenant_server.TenantProcesses(
        command=[sys.executable, "-c", FAKE_CHILD],
        base_env={"PATH": "/usr/bin:/bin", "ANTHROPIC_API_KEY": "platform-key",
                  "TELEGRAM_BOT_TOKEN": "platform-bot", "TINI_TENANTS_DIR": str(tenants),
                  "PORT": "9000"},
        owned={"TELEGRAM_BOT_TOKEN"}, ready_timeout=15)
    started = threading.Event()
    box = {}

    def ready(server):
        box["server"] = server
        started.set()

    threading.Thread(target=tenant_server.serve, kwargs={
        "port": 0, "processes": processes, "ready": ready}, daemon=True).start()
    assert started.wait(30)
    yield f"http://127.0.0.1:{box['server'].server_address[1]}", processes
    box["server"].shutdown()


def fetch(base, tenant, path, body=None):
    request = urllib.request.Request(base + path, data=body,
                                     headers={"Host": f"{tenant}.localhost", "Cookie": "a=1"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers


def test_each_tenant_runs_in_its_own_process_and_directory(proxy, tenants):
    base, _ = proxy
    seen = {}
    for slug in ("acme", "globex"):
        status, raw, _ = fetch(base, slug, "/api/data?x=1")
        assert status == 200
        seen[slug] = json.loads(raw)
        assert Path(seen[slug]["home"]) == tenants / slug
        assert Path(seen[slug]["cwd"]).resolve() == (tenants / slug).resolve()
        assert seen[slug]["host"] == f"{slug}.localhost"
        assert seen[slug]["path"] == "/api/data?x=1"
    assert seen["acme"]["pid"] != seen["globex"]["pid"]


def test_children_get_platform_model_keys_but_not_platform_integrations(proxy):
    base, _ = proxy
    env = json.loads(fetch(base, "acme", "/")[1])["env"]
    assert env["ANTHROPIC_API_KEY"] == "platform-key"
    assert env["TELEGRAM_BOT_TOKEN"] is None        # the tenant's own .env provides it
    assert env["TINI_TENANTS_DIR"] is None and env["PORT"] is None


def test_every_tenant_has_its_own_env_file(tenants):
    for slug in ("acme", "globex"):
        assert (tenants / slug / ".env").is_file()


def test_bodies_cookies_and_status_pass_through(proxy):
    base, _ = proxy
    status, raw, headers = fetch(base, "globex", "/api/auth", body=b'{"action":"login"}')
    assert status == 201
    assert json.loads(raw) == {"body": '{"action":"login"}', "cookie": "a=1"}
    assert headers["Set-Cookie"].startswith("tini_session=x")


def test_event_streams_arrive_as_they_are_written(proxy):
    base, _ = proxy
    request = urllib.request.Request(base + "/stream", headers={"Host": "acme.localhost"})
    with urllib.request.urlopen(request, timeout=20) as response:
        assert response.readline() == b"data: first\n"   # before the child's 0.5 s pause ends
        assert b"second" in response.read()


def test_unknown_tenants_are_not_proxied(proxy):
    base, _ = proxy
    assert fetch(base, "initech", "/")[0] == 404
    status, _, _ = fetch(base, "", "/")  # bare host: no tenant at all
    assert status == 404


def test_a_dead_child_is_started_again(proxy):
    base, _ = proxy
    first = json.loads(fetch(base, "acme", "/")[1])["pid"]
    fetch(base, "acme", "/die")
    status, raw, _ = fetch(base, "acme", "/")
    assert status == 200
    assert json.loads(raw)["pid"] != first


def test_tenant_owned_env_keeps_model_keys_shared():
    owned = tenant_server.tenant_owned_env()
    assert {"TELEGRAM_BOT_TOKEN", "DISCORD_BOT_TOKEN", "NOTION_TOKEN", "TINI_GMAIL"} <= owned
    assert "OPENAI_API_KEY" not in owned and "ANTHROPIC_API_KEY" not in owned
