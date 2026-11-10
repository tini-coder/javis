"""Tenancy — one Tini home per organisation, chosen per request.

Off unless TINI_TENANTS_DIR is set. Then every organisation (tenant) is a
directory under it, and that directory is a complete TINI_HOME: its own
state.db (users, roles, permissions, memory, chat, records), SOUL.md, skills,
inbox and traces. Nothing is shared at the data level, so there is no
`tenant_id` column to forget in a query.

    TINI_TENANTS_DIR/
      acme/      <- acme.example.com      (a full .tini home)
      globex/    <- globex.example.com

How a request finds its tenant: the first label of the Host header
(`acme.localhost:9000` -> acme), or the X-Tini-Tenant header when
TINI_TENANT_HEADER=1 (only behind a proxy that sets it). The dashboard puts the
slug in a context variable for the request; `config.load_settings()` reads it,
so every `load_settings().home` already points at the right directory.

What one process cannot separate: its environment (.env keys, integrations)
and what it runs in the background (tickers, watchers, chat gateways). Under
`tini dashboard` those stay the platform's, so the dashboard refuses the
endpoints that write .env while tenancy is on. `tini tenant serve`
(ops/tenant_server.py) separates them too: one dashboard process per tenant,
each with its own `<tenant>/.env`, behind one port.
"""

from __future__ import annotations

import contextvars
import os
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_current: contextvars.ContextVar[str | None] = contextvars.ContextVar("tini_tenant", default=None)


def tenants_dir() -> Path | None:
    value = os.getenv("TINI_TENANTS_DIR", "").strip()
    # Absolute, so a tenant process started with cwd=<tenant> (tenant_server)
    # still gets a TINI_HOME that points at its own directory.
    return Path(value).expanduser().resolve() if value else None


def enabled() -> bool:
    return tenants_dir() is not None


def current() -> str | None:
    return _current.get()


def valid(slug: str) -> bool:
    return bool(SLUG.match(slug or ""))


def home_for(slug: str) -> Path:
    """The tenant's home. Raises LookupError for anything that is not an
    existing tenant, so a typo'd subdomain can never create one."""
    root = tenants_dir()
    if root is None or not valid(slug):
        raise LookupError(f"unknown tenant '{slug}'")
    home = root / slug
    if not home.is_dir():
        raise LookupError(f"unknown tenant '{slug}'")
    return home


def list_tenants() -> list[str]:
    root = tenants_dir()
    if root is None or not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_dir() and valid(p.name))


def resolve(host: str, header: str = "") -> str | None:
    """The tenant slug a request names, or None. Validity only; existence is
    home_for's job."""
    if os.getenv("TINI_TENANT_HEADER", "") in ("1", "true", "yes") and header:
        slug = header.strip().lower()
        return slug if valid(slug) else None
    name = (host or "").split(":", 1)[0].strip().lower()
    labels = name.split(".")
    # "acme.localhost" or "acme.example.com" -> acme; a bare "localhost" or an
    # IP address names no tenant.
    if len(labels) < 2 or name.replace(".", "").isdigit():
        return None
    return labels[0] if valid(labels[0]) else None


@contextmanager
def use(slug: str | None) -> Iterator[None]:
    """Run a block as `slug` (None = the single-tenant home)."""
    token = _current.set(slug)
    try:
        yield
    finally:
        _current.reset(token)


def spawn(target: Callable, *args, name: str | None = None, daemon: bool = True) -> threading.Thread:
    """threading.Thread that carries the caller's tenant. A plain Thread starts
    with an empty context, so work kicked off by acme's request would silently
    run against the default home."""
    ctx = contextvars.copy_context()
    thread = threading.Thread(target=ctx.run, args=(target, *args), name=name, daemon=daemon)
    thread.start()
    return thread


def create(slug: str) -> Path:
    """Make a tenant directory. The admin user is created separately (CLI),
    because a fresh tenant must never be claimable from the web."""
    root = tenants_dir()
    if root is None:
        raise ValueError("set TINI_TENANTS_DIR first")
    if not valid(slug):
        raise ValueError("tenant names are 1-40 chars: lowercase letters, digits, '-'")
    home = root / slug
    if home.exists():
        raise ValueError(f"tenant '{slug}' already exists")
    home.mkdir(parents=True)
    (home / ".env").write_text("# this organisation's own keys and integrations "
                               "(used by `tini tenant serve`)\n")
    return home


def cli_main(args: list[str]) -> int:
    """`tini tenant list` | `tini tenant create <name> <admin-username>` |
    `tini tenant serve` (one process per tenant, see ops/tenant_server.py).

    The admin password is read from stdin (piped) or prompted, never taken as
    an argument, so it stays out of shell history and `ps`."""
    import getpass
    import sys

    import tini.config  # noqa: F401  -- loads .env, which is where TINI_TENANTS_DIR usually lives

    if not enabled():
        print("Tenancy is off. Set TINI_TENANTS_DIR=/path/to/tenants to turn it on.")
        return 1
    if args[:1] == ["list"]:
        names = list_tenants()
        print("\n".join(names) if names else f"no tenants in {tenants_dir()}")
        return 0
    if args == ["serve"]:
        from tini.ops.tenant_server import serve

        serve()
        return 0
    if len(args) == 3 and args[0] == "create":
        slug, username = args[1], args[2]
        password = (sys.stdin.readline().rstrip("\n") if not sys.stdin.isatty()
                    else getpass.getpass(f"Password for {username} (12+ chars): "))
        if len(password) < 12:
            print("password must be at least 12 characters")
            return 1
        from tini.db import connect
        from tini.ops.auth import setup_admin

        try:
            home = create(slug)
        except PermissionError:
            print(f"cannot create {tenants_dir() / slug}: permission denied. Point "
                  "TINI_TENANTS_DIR at a folder you can write (e.g. ~/tini-tenants).")
            return 1
        except ValueError as exc:
            print(exc)
            return 1
        conn = connect(home)          # creates state.db: schema + default roles
        admin = setup_admin(conn, username, password)
        conn.close()
        if admin is None:
            print("could not create the admin user")
            return 1
        print(f"created tenant '{slug}' at {home}, admin '{username}'. "
              f"Open http://{slug}.localhost:9000 (or {slug}.<your domain>).")
        return 0
    print("usage: tini tenant list | tini tenant create <name> <admin-username> | tini tenant serve")
    return 2
