"""The browser gateway's agent — one Tini, shared by every tab.

The dashboard is a gateway like the CLI or Telegram: it only moves text. But
unlike those it is multi-threaded (a stdlib ThreadingHTTPServer) and long-lived
across page refreshes, so it needs two things the other gateways don't:

  ONE agent, built lazily on the first chat and reused, behind `agent_lock` so
  turns run one at a time. Correct for a single-user local tool, and required:
  the SQLite connection is shared across worker threads.

  ONE chat thread per dashboard RUN, dated, resumed on restart. Never the
  eternal "default" session — a returning user should see their conversation,
  not an infinite scroll of every chat they have ever had. `maybe_rotate_session`
  handles the other half of that: come back after an idle gap and you get a new
  thread, with the old one one click away in History. (Live bug this fixes: a
  tester came back days later and their new message landed in a week-old
  32-message thread.)

With tenancy on (tini/tenancy.py) "one" means one per TENANT: each organisation
gets its own agent, lock and chat thread, keyed by the request's tenant, and the
least recently used agents are closed once more than TINI_TENANT_AGENTS (8) are
alive. Off, the key is always None and this is exactly the single agent.

This lives in its own module because two callers mutate the singleton —
dashboard.py builds it for a chat, settings_api rebuilds it when you switch
provider — and a module global can only be rebound by the module that owns it.
Import the MODULE, not the name: `browser_agent.current()` sees the swap,
`from browser_agent import _agent` freezes None forever.
"""

from __future__ import annotations

import os
import threading
from collections import OrderedDict
from datetime import UTC, datetime

from tini import tenancy
from tini.config import load_settings
from tini.db import connect

# One agent per tenant (None = single-tenant). Built lazily (first chat), reused
# across the threaded server's workers via a cross-thread connection + a lock
# so one tenant's chats run one at a time — correct for a local tool, and it
# never makes acme wait on globex.
_agents: OrderedDict[str | None, object] = OrderedDict()
_locks: dict[str | None, threading.Lock] = {}
_sessions: dict[str | None, str] = {}  # each tenant's chat thread (dated; stable across refreshes)
_registry_lock = threading.Lock()


def _lock_for(key: str | None) -> threading.Lock:
    with _registry_lock:
        return _locks.setdefault(key, threading.Lock())


class _TenantLock:
    """`with agent_lock:` takes the CURRENT tenant's lock. Callers keep the
    one name they always used; which lock it is follows the request."""

    _held = threading.local()

    def __enter__(self):
        lock = _lock_for(tenancy.current())
        lock.acquire()
        stack = getattr(self._held, "stack", None) or []
        stack.append(lock)
        self._held.stack = stack
        return self

    def __exit__(self, *exc):
        self._held.stack.pop().release()
        return False


agent_lock = _TenantLock()


def dash_session() -> str:
    """The thread new dashboard chats belong to. Resolved once per process
    (per tenant): RESUME the most recent dashboard thread (so a restart keeps
    the chat on screen), else start a fresh dated one. Never the eternal 'default'."""
    key = tenancy.current()
    if key not in _sessions:
        try:
            conn = connect(load_settings().home)
            _sessions[key] = resume_or_new_session(conn)
            conn.close()
        except Exception:
            _sessions[key] = datetime.now().strftime("dashboard-%Y%m%d-%H%M%S")
    return _sessions[key]


def resume_or_new_session(conn) -> str:
    """Pick this run's thread: RESUME the most recent dashboard thread if its
    last message is still fresh (within the idle window), else start a new dated
    one. Without this, every server restart minted a brand-new empty thread and
    the visible chat 'vanished' (it was only parked under the old id). An idle
    gap still rotates — that's maybe_rotate_session's job once we're running."""
    idle_min = int(os.getenv("TINI_SESSION_IDLE_MINUTES", "60"))
    # Match by source, not id prefix: "+ New chat" makes 's-...' ids, so a
    # 'dashboard-%' filter would orphan those threads on restart. Every dashboard
    # message is tagged source='dashboard' — that's the reliable signal.
    row = conn.execute(
        "SELECT session_id, MAX(created_at) AS last_at FROM chat_log "
        "WHERE source='dashboard' GROUP BY session_id "
        "ORDER BY last_at DESC LIMIT 1"
    ).fetchone()
    if row and row["last_at"]:
        try:
            last = datetime.strptime(row["last_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
            if idle_min <= 0 or (datetime.now(UTC) - last).total_seconds() <= idle_min * 60:
                return row["session_id"]
        except ValueError:
            pass
    return datetime.now().strftime("dashboard-%Y%m%d-%H%M%S")


def _evict_idle() -> None:
    """Close least recently used agents beyond TINI_TENANT_AGENTS. An agent
    mid-turn (its lock held) is skipped, never closed under a running chat."""
    limit = max(1, int(os.getenv("TINI_TENANT_AGENTS", "8")))
    for key in list(_agents)[:-limit] if len(_agents) > limit else []:
        lock = _lock_for(key)
        if lock.acquire(blocking=False):
            try:
                agent = _agents.pop(key, None)
                if agent is not None:
                    agent.close()
            finally:
                lock.release()


def get_agent():
    key = tenancy.current()
    agent = _agents.get(key)
    if agent is None:
        from tini.app import Tini

        settings = load_settings()
        settings.ensure_home()
        conn = connect(settings.home, check_same_thread=False)
        agent = _agents[key] = Tini(settings=settings, conn=conn)
        # A dashboard run resumes its last recent thread (so a restart/refresh
        # keeps the chat on screen), or starts fresh if that thread is idle.
        # The SAME id collect() already reported (dash_session), so the dock and
        # the agent agree. Resolving it a second time here minted a different
        # dated id seconds later on a fresh run, and the dock's live poll then
        # replaced the just-finished turn with the other (empty) thread.
        agent.session.session_id = dash_session()
        _evict_idle()
    _agents.move_to_end(key)
    return agent


def maybe_rotate_session(agent) -> None:
    """A returning user should get a FRESH thread, not last week's. If the
    current session's newest message is older than TINI_SESSION_IDLE_MINUTES
    (default 60), rotate to a new dated session id — the old thread stays one
    click away in History. Live bug: a tester came back days later and their
    new chat landed in a week-old 32-message thread."""
    idle_min = int(os.getenv("TINI_SESSION_IDLE_MINUTES", "60"))
    if idle_min <= 0:
        return
    row = agent.conn.execute("SELECT MAX(created_at) FROM chat_log WHERE session_id=?",
                             (agent.session.session_id,)).fetchone()
    if not row or not row[0]:
        return
    try:  # sqlite datetime('now') is UTC "YYYY-MM-DD HH:MM:SS"
        last = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    except ValueError:
        return
    if (datetime.now(UTC) - last).total_seconds() > idle_min * 60:
        agent.session.start_new(datetime.now().strftime("dashboard-%Y%m%d-%H%M%S"))


def current():
    """This tenant's agent, or None if nobody has chatted yet. Read-only peek —
    use this for status (collect, tools_info) so a page load never pays for
    building an agent nobody asked for."""
    return _agents.get(tenancy.current())


def rebuild() -> str | None:
    """Rebuild the shared agent from the CURRENT environment, so a provider or
    model switch is live on the next message. Returns an error string on
    failure — in which case the OLD agent is kept running, because a broken key
    should not also take away the working agent you already had.

    The global is rebound here rather than by the caller: this module owns it,
    and a `global` statement in someone else's file is how two writers end up
    disagreeing about which agent is live."""
    key = tenancy.current()
    with agent_lock:
        old = _agents.get(key)
        try:
            from tini.app import Tini

            settings = load_settings()
            settings.ensure_home()
            conn = connect(settings.home, check_same_thread=False)
            fresh = Tini(settings=settings, conn=conn)
            # Carry the CONVERSATION across the swap. A settings change swaps the
            # brain, not the thread — but a brand-new Tini starts on the eternal
            # 'default' session, so without this line switching provider silently
            # dumped you into a different chat and your history vanished from the
            # dock. Same id get_agent() uses, so both doors agree.
            fresh.session.session_id = (
                old.session.session_id if old is not None else dash_session()
            )
            _sessions[key] = fresh.session.session_id
            _agents[key] = fresh
        except (Exception, SystemExit) as exc:   # get_client raises SystemExit
            return str(exc)
    if old is not None:
        old.close()
    return None
