"""DETERMINISTIC EVAL — the Content Radar's state reaches the sidebar through the existing poll."""

import threading
from pathlib import Path

from tini.ops import radar

STATIC = Path(__file__).resolve().parents[2] / "tini" / "ops" / "static"


def _run_and_wait(monkeypatch, outcome):
    monkeypatch.setattr(radar, "_bg", {"running": False, "error": "", "started_at": "", "finished_at": ""})
    done = threading.Event()

    def fake_run(tini, observer=None):
        done.wait(5)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(radar, "run_radar", fake_run)
    assert radar.start_background(object()) is True
    running = radar.background_status()
    done.set()
    for t in threading.enumerate():
        if t.name == "radar":
            t.join(5)
    return running, radar.background_status()


def test_a_finished_run_records_when_it_finished(monkeypatch):
    running, after = _run_and_wait(monkeypatch, {"draft_path": "x.md"})
    assert running["running"] and not running["finished_at"]
    assert not after["running"] and after["finished_at"] and after["error"] == ""


def test_a_failed_run_keeps_the_error_and_still_records_the_time(monkeypatch):
    _, after = _run_and_wait(monkeypatch, RuntimeError("boom"))
    assert "boom" in after["error"] and after["finished_at"]


def test_the_dashboard_payload_and_sidebar_carry_the_radar_state(tmp_path, monkeypatch):
    monkeypatch.setenv("TINI_HOME", str(tmp_path))
    from tini.ops.dashboard import collect
    assert set(collect()["radar"]) >= {"running", "error", "started_at", "finished_at"}
    main = (STATIC / "js" / "main.js").read_text(encoding="utf-8")
    assert "function paintRadarBadge(" in main and "paintRadarBadge(" in main.split("function render(){")[1]
    assert 'id="n-signals"' in (STATIC / "index.html").read_text(encoding="utf-8")


def test_the_badge_survives_a_poll_without_radar_data_and_does_not_blink():
    main = (STATIC / "js" / "main.js").read_text(encoding="utf-8")
    radar_js = (STATIC / "js" / "radar.js").read_text(encoding="utf-8")
    assert "let radarState" in main and "setRadarState(D.radar)" in main, "state is kept outside D"
    assert "if (!next) return;" in main, "a poll that lacks radar data must not wipe the state"
    assert "wasRunning && !radarState.running" in main, "a run seen ending counts as finished even without a timestamp"
    assert "el.dataset.sig === sig" in main, "the svg is replaced only when the state changes, so the spinner never restarts"
    assert "setRadarState(radarData)" in radar_js
    assert 'stroke-width="1.5"' in main
