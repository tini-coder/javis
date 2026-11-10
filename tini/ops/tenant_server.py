"""`tini tenant serve` — one dashboard PROCESS per organisation, behind one port.

In-process tenancy (`tini dashboard` with TINI_TENANTS_DIR set) separates the
DATA: each request runs against its tenant's home. What it cannot separate is
everything a process owns: the environment (.env keys and integrations), the
background ticker, the watchers and the chat gateways (Telegram, Discord,
WhatsApp) all belong to one process, so they ran for TINI_HOME only.

This module closes that gap the plain way: every tenant gets its own
`tini dashboard` child, started in its own directory, so the child's .env,
gateways, background agents and watchers are that organisation's alone. A
small reverse proxy routes each request by Host to the right child.

    browser -> acme.example.com:9000 --proxy--> child (cwd=tenants/acme, TINI_HOME=tenants/acme)
            -> globex.example.com:9000 -proxy--> child (cwd=tenants/globex, ...)

Environment, in order of precedence inside a child:
  1. the platform's environment (this process, incl. the platform .env) MINUS
     every integration field (tokens, bot ids, calendar flags). Model keys and
     model settings stay: they are what the platform provides to everyone.
  2. the tenant's own `<tenant>/.env`, loaded by the child (it runs with that
     directory as cwd). Its gateway tokens, integration keys, and its own model
     key if the platform set none. Settings saved from that tenant's dashboard
     are written here.

Children are started at boot (so every tenant's gateways and tickers run
without waiting for a visitor), restarted when they die, and stopped together.
Stdlib only.
"""

from __future__ import annotations

import http.client
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tini import tenancy

# Headers that describe one hop, not the message (RFC 9110 section 7.6.1).
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
              "te", "trailer", "transfer-encoding", "upgrade", "proxy-connection"}
# Tenancy is a property of THIS process; a child is a plain single-home dashboard.
PARENT_ONLY = ("TINI_TENANTS_DIR", "TINI_TENANT_HEADER", "PORT")


def tenant_owned_env() -> set[str]:
    """Env fields each organisation configures for itself: every integration's
    fields (integrations.py), except model-provider keys, which stay shared."""
    from tini.integrations import INTEGRATIONS
    from tini.loop.models import PROVIDERS

    provider_keys = {p.key_env for p in PROVIDERS.values()}
    return {f.name for item in INTEGRATIONS for f in item.env} - provider_keys


def child_env(base: Mapping[str, str], home: Path, port: int,
              owned: set[str]) -> dict[str, str]:
    env = {k: v for k, v in base.items() if k not in owned and k not in PARENT_ONLY}
    env["TINI_HOME"] = str(home)
    env["TINI_DASHBOARD_PORT"] = str(port)
    env["PYTHONUNBUFFERED"] = "1"
    return env


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TenantProcesses:
    """Start, find, restart and stop one child per tenant."""

    def __init__(self, command: list[str] | None = None,
                 base_env: Mapping[str, str] | None = None,
                 owned: set[str] | None = None, ready_timeout: float = 30.0):
        self.command = command or [sys.executable, "-m", "tini", "dashboard"]
        self.base_env = dict(os.environ if base_env is None else base_env)
        self.owned = tenant_owned_env() if owned is None else owned
        self.ready_timeout = ready_timeout
        self._children: dict[str, tuple[subprocess.Popen, int]] = {}
        self._lock = threading.Lock()
        self._starting: dict[str, threading.Lock] = {}
        self._stopping = threading.Event()

    def port_for(self, slug: str) -> int:
        """The running child's port, starting (or restarting) it if needed.
        Raises LookupError for an unknown tenant."""
        home = tenancy.home_for(slug)
        with self._lock:
            slug_lock = self._starting.setdefault(slug, threading.Lock())
        # Per tenant, so one slow start never holds up the other organisations,
        # and a second request waits for the child to be READY, not just spawned.
        with slug_lock:
            child = self._children.get(slug)
            if child and child[0].poll() is None:
                return child[1]
            port = free_port()
            # Without its own .env, the child's upward search could land on the
            # platform's .env and write tenant settings into it.
            (home / ".env").touch(exist_ok=True)
            proc = subprocess.Popen(self.command, cwd=home,
                                    env=child_env(self.base_env, home, port, self.owned))
            with self._lock:
                self._children[slug] = (proc, port)
            self._wait_ready(proc, port, slug)
            return port

    def _wait_ready(self, proc: subprocess.Popen, port: int, slug: str) -> None:
        deadline = time.monotonic() + self.ready_timeout
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"tenant '{slug}' exited with code {proc.returncode}")
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError(f"tenant '{slug}' did not start within {self.ready_timeout:.0f}s")

    def start_all(self) -> None:
        for slug in tenancy.list_tenants():
            try:
                self.port_for(slug)
            except RuntimeError as exc:
                print(exc, file=sys.stderr)

    def watch(self, every: float = 5.0) -> threading.Thread:
        """Restart children that died, so a tenant's gateways and tickers come
        back without anyone visiting its dashboard."""
        def loop():
            while not self._stopping.wait(every):
                with self._lock:
                    dead = [s for s, (p, _) in self._children.items() if p.poll() is not None]
                for slug in dead:
                    print(f"tenant '{slug}' stopped; restarting", file=sys.stderr)
                    try:
                        self.port_for(slug)
                    except (RuntimeError, LookupError) as exc:
                        print(exc, file=sys.stderr)
        thread = threading.Thread(target=loop, name="tenant-watch", daemon=True)
        thread.start()
        return thread

    def stop_all(self) -> None:
        self._stopping.set()
        with self._lock:
            children = list(self._children.values())
            self._children.clear()
        for proc, _ in children:
            proc.terminate()
        for proc, _ in children:
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


def make_handler(processes: TenantProcesses) -> type[BaseHTTPRequestHandler]:
    class Proxy(BaseHTTPRequestHandler):
        # HTTP/1.0: one request per connection, and a body without a length
        # (a server-sent-event stream) simply ends when the child closes it.
        protocol_version = "HTTP/1.0"

        def _forward(self) -> None:
            slug = tenancy.resolve(self.headers.get("Host", ""),
                                   self.headers.get("X-Tini-Tenant", ""))
            try:
                port = processes.port_for(slug or "")
            except LookupError:
                self._plain(404, "unknown organisation")
                return
            except RuntimeError as exc:
                self._plain(502, str(exc))
                return
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_BY_HOP}
            upstream = http.client.HTTPConnection("127.0.0.1", port, timeout=None)
            try:
                upstream.request(self.command, self.path, body=body, headers=headers)
                resp = upstream.getresponse()
            except OSError as exc:
                upstream.close()
                self._plain(502, f"tenant '{slug}' unreachable: {exc}")
                return
            try:
                self.send_response(resp.status, resp.reason)
                for key, value in resp.getheaders():
                    # send_response already wrote this hop's Server and Date
                    if key.lower() not in HOP_BY_HOP | {"server", "date"}:
                        self.send_header(key, value)
                self.end_headers()
                # read1 returns what has arrived, so event streams are not held back.
                while chunk := resp.read1(65536):
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass  # the browser went away (closed tab, EventSource reconnect)
            finally:
                upstream.close()

        def _plain(self, status: int, text: str) -> None:
            data = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _forward

        def log_message(self, *args) -> None:  # the children log their own requests
            pass

    return Proxy


def _interrupt(*_) -> None:
    raise KeyboardInterrupt


def serve(port: int | None = None, host: str | None = None,
          processes: TenantProcesses | None = None,
          ready: Callable[[ThreadingHTTPServer], None] | None = None) -> None:
    processes = processes or TenantProcesses()
    port = port if port is not None else int(os.getenv("TINI_DASHBOARD_PORT") or os.getenv("PORT") or 9000)
    host = host or os.getenv("TINI_SERVE_HOST", "127.0.0.1")
    server = ThreadingHTTPServer((host, port), make_handler(processes))
    server.daemon_threads = True
    processes.start_all()
    processes.watch()
    bound = server.server_address[1]
    for slug in tenancy.list_tenants():
        print(f"  {slug:<16} http://{slug}.localhost:{bound}")
    print(f"Tini tenants -> port {bound}, one process each (Ctrl-C to stop)")
    if ready:
        ready(server)
    if threading.current_thread() is threading.main_thread():
        # `docker stop` / systemd send SIGTERM: stop the children too, not just us.
        signal.signal(signal.SIGTERM, _interrupt)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        processes.stop_all()
