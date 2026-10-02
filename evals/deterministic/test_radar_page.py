"""DETERMINISTIC EVAL — CRM > Signals shows the content radar: a run button and
the saved reports, newest first, with the run happening off the request thread."""

import threading
import time
from pathlib import Path

from tini.ops import radar

ROOT = Path(__file__).parents[2]


def test_page_wires_run_button_and_report_list():
    js = (ROOT / "tini" / "ops" / "static" / "js" / "radar.js").read_text(encoding="utf-8")
    index = (ROOT / "tini" / "ops" / "static" / "index.html").read_text(encoding="utf-8")
    dashboard = (ROOT / "tini" / "ops" / "dashboard.py").read_text(encoding="utf-8")
    assert "/static/js/radar.js" in index
    assert 'fetch("/api/radar/run"' in js and 'fetch("/api/radar")' in js
    assert '"/api/radar": "settings.read"' in dashboard
    assert '"/api/radar/run": "settings.write"' in dashboard


def test_list_reports_newest_first_and_ignores_raw_files(tmp_path):
    folder = tmp_path / "radar"
    folder.mkdir()
    (folder / "2026-10-01.md").write_text("old")
    (folder / "2026-10-03.md").write_text("new")
    (folder / "raw-2026-10-03.json").write_text("{}")
    assert [r["date"] for r in radar.list_reports(tmp_path)] == ["2026-10-03", "2026-10-01"]
    assert radar.list_reports(tmp_path / "missing") == []


def test_only_one_background_run_at_a_time(monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(radar, "run_radar", lambda tini: (gate.wait(5), {"draft_path": "x"})[1])
    assert radar.start_background(object()) is True
    assert radar.start_background(object()) is False, "a second click must not start a second run"
    assert radar.background_status()["running"] is True
    gate.set()
    for _ in range(50):
        if not radar.background_status()["running"]:
            break
        time.sleep(0.02)
    assert radar.background_status() == {**radar.background_status(), "running": False, "error": ""}
