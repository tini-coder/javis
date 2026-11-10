"""Persistence and live-agent behavior for the dashboard JEV setting."""

from __future__ import annotations

from types import SimpleNamespace

from tini.ops import browser_agent, settings_api


def test_jev_toggle_persists_and_reloads_from_settings(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TINI_JEV_ENABLED", raising=False)
    rebuilds = []
    monkeypatch.setattr(browser_agent, "rebuild", lambda: rebuilds.append(True))

    assert settings_api.settings_info()["jev_enabled"] is False
    enabled = settings_api.apply_settings({"jev_enabled": "1"})
    assert enabled["ok"] is True
    assert enabled["jev_enabled"] is True
    assert "TINI_JEV_ENABLED='1'" in (tmp_path / ".env").read_text()
    assert settings_api.settings_info()["jev_enabled"] is True

    disabled = settings_api.apply_settings({"jev_enabled": ""})
    assert disabled["ok"] is True
    assert disabled["jev_enabled"] is False
    assert "TINI_JEV_ENABLED=''" in (tmp_path / ".env").read_text()
    assert settings_api.settings_info()["jev_enabled"] is False
    assert len(rebuilds) == 2


def test_settings_rebuild_carries_the_existing_dashboard_session(monkeypatch):
    from tini import app as app_module

    old = SimpleNamespace(session=SimpleNamespace(session_id="dashboard-kept"), closed=False)
    old.close = lambda: setattr(old, "closed", True)
    fresh_agent = SimpleNamespace(session=SimpleNamespace(session_id="default"))
    connection = object()
    monkeypatch.setattr(browser_agent, "_agents", type(browser_agent._agents)({None: old}))
    monkeypatch.setattr(browser_agent, "connect", lambda *args, **kwargs: connection)
    monkeypatch.setattr(
        browser_agent, "load_settings",
        lambda: SimpleNamespace(home="unused", ensure_home=lambda: "unused"),
    )
    monkeypatch.setattr(app_module, "Tini", lambda **kwargs: fresh_agent, raising=False)

    assert browser_agent.rebuild() is None
    assert fresh_agent.session.session_id == "dashboard-kept"
    assert browser_agent.current() is fresh_agent
    assert old.closed is True


def test_failed_rebuild_rolls_back_setting_and_returns_safe_error(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TINI_JEV_ENABLED", raising=False)
    monkeypatch.setattr(
        browser_agent, "rebuild",
        lambda: "TYPESAFE_API_KEY=private-secret",
    )

    result = settings_api.apply_settings({"jev_enabled": "1"})

    assert result.get("ok") is not True
    assert "error" in result
    assert "private-secret" not in result["error"]
    assert "TINI_JEV_ENABLED" not in __import__("os").environ
    assert not (tmp_path / ".env").exists()
    assert settings_api.settings_info()["jev_enabled"] is False


def test_invalid_jev_toggle_is_rejected(monkeypatch):
    from tini.ops import settings_api

    result = settings_api.apply_settings({"jev_enabled": "perhaps"})

    assert result.get("ok") is not True
    assert "jev_enabled" in result["error"]
