"""DETERMINISTIC EVAL — the dashboard RESUMES its last recent thread.

Live bug Sean hit: every time the server restarted (which happens a lot during
dev), the chat 'vanished' — _dash_session minted a brand-new dated thread each
process, so the dock loaded empty and the real conversation was parked under the
previous timestamped id. Fix: on startup, resume the most recent dashboard
thread if its last message is still within the idle window; else start fresh."""

from __future__ import annotations

from evals.helpers import ScriptedClient, make_tini
from tini.ops.browser_agent import resume_or_new_session


def _seed(app, session_id, age_minutes, source="dashboard"):
    app.conn.execute(
        "INSERT INTO chat_log (role, content, session_id, created_at, source) "
        "VALUES ('user', 'hi', ?, datetime('now', ?), ?)",
        (session_id, f"-{age_minutes} minutes", source),
    )
    app.conn.commit()


def test_recent_dashboard_thread_is_resumed(tmp_path, monkeypatch):
    monkeypatch.setenv("TINI_SESSION_IDLE_MINUTES", "60")
    app = make_tini(tmp_path / "home", client=ScriptedClient([]))
    _seed(app, "dashboard-20260101-120000", age_minutes=5)     # fresh
    assert resume_or_new_session(app.conn) == "dashboard-20260101-120000"


def test_idle_thread_is_not_resumed(tmp_path, monkeypatch):
    monkeypatch.setenv("TINI_SESSION_IDLE_MINUTES", "60")
    app = make_tini(tmp_path / "home", client=ScriptedClient([]))
    _seed(app, "dashboard-20260101-120000", age_minutes=120)   # 2h idle > 60m
    got = resume_or_new_session(app.conn)
    assert got != "dashboard-20260101-120000"
    assert got.startswith("dashboard-")


def test_most_recent_of_several_threads_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("TINI_SESSION_IDLE_MINUTES", "60")
    app = make_tini(tmp_path / "home", client=ScriptedClient([]))
    _seed(app, "dashboard-20260101-090000", age_minutes=40)
    _seed(app, "dashboard-20260101-100000", age_minutes=10)    # newer
    assert resume_or_new_session(app.conn) == "dashboard-20260101-100000"


def test_only_dashboard_source_threads_are_resumed(tmp_path, monkeypatch):
    """A recent telegram/cli thread must not hijack the dashboard's resume —
    matched by source, not id."""
    monkeypatch.setenv("TINI_SESSION_IDLE_MINUTES", "60")
    app = make_tini(tmp_path / "home", client=ScriptedClient([]))
    _seed(app, "telegram-12345", age_minutes=1, source="telegram")
    got = resume_or_new_session(app.conn)
    assert got.startswith("dashboard-") and got != "telegram-12345"


def test_new_chat_s_prefixed_thread_is_resumed(tmp_path, monkeypatch):
    """Regression: '+ New chat' creates 's-...' ids. Resuming by source (not a
    'dashboard-%' id filter) means those threads survive a restart too — the bug
    Sean hit where a new chat 'vanished' when the server bounced."""
    monkeypatch.setenv("TINI_SESSION_IDLE_MINUTES", "60")
    app = make_tini(tmp_path / "home", client=ScriptedClient([]))
    _seed(app, "s-20260101-120000", age_minutes=3, source="dashboard")
    assert resume_or_new_session(app.conn) == "s-20260101-120000"


def test_agent_writes_to_the_thread_the_dock_was_told(monkeypatch):
    """A fresh run (no recent thread) must not mint TWO ids: collect() reports
    dash_session() to the dock, and get_agent() used to resolve again seconds
    later — the reply was saved to the second id and the dock's live poll then
    replaced it with the first (empty) thread, so the message vanished."""
    import itertools

    import tini.app
    from tini.ops import browser_agent

    ids = (f"dashboard-20261003-1328{n:02d}" for n in itertools.count())
    monkeypatch.setattr(browser_agent, "resume_or_new_session", lambda conn: next(ids))
    monkeypatch.setattr(browser_agent, "_sessions", {})
    monkeypatch.setattr(browser_agent, "_agents", type(browser_agent._agents)())
    monkeypatch.setattr(browser_agent, "connect", lambda *a, **k: None)

    class FakeTini:
        def __init__(self, settings, conn):
            self.session = type("S", (), {"session_id": "default"})()

    monkeypatch.setattr(tini.app, "Tini", FakeTini)
    told = browser_agent.dash_session()
    assert browser_agent.get_agent().session.session_id == told
