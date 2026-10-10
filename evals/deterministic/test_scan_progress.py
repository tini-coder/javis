"""DETERMINISTIC EVAL — a dashboard scan runs in the background and narrates itself.

The scan button used to hold an HTTP request open for the whole 30-60s scan,
with nothing on screen but "Quét...": people left. Now the request returns a
job at once and every step lands in scan_jobs.progress for the page to show.
"""

import threading
import time

import pytest

from tini.db import connect
from tini.ops import social_leads
from tini.services.scanners import login
from tini.services.scanners.facebook import FacebookLoginRequired


def _wait(home, job_id, until):
    for _ in range(300):
        conn = connect(home)
        job = social_leads.get_scan_job(conn, job_id)
        conn.close()
        if until(job):
            return job
        time.sleep(0.01)
    raise AssertionError(f"job never reached the expected state: {job}")


@pytest.fixture
def home(tmp_path):
    connect(tmp_path).close()
    return tmp_path


def test_scan_returns_at_once_and_reports_each_step(home, monkeypatch):
    gate = threading.Event()

    def fake_job(conn, job_id, channel_id, limit=20, report=None, publish=None):
        report("Đang đọc bài: 10/30")
        gate.wait(2)   # still scanning while the test looks
        report("Xong: 3 lead mới, 0 đã có từ trước")
        conn.execute("UPDATE scan_jobs SET status='COMPLETED', leads_found_count=3 WHERE id=?", (job_id,))
        conn.commit()
        return 3

    monkeypatch.setattr("tini.services.scanners.worker.process_scan_job", fake_job)
    job = social_leads.start_scan_job(home, "facebook")
    assert job["status"] == "RUNNING", "the request must not wait for the scan"

    mid = _wait(home, job["id"], lambda j: any("10/30" in s["step"] for s in j["progress"]))
    assert mid["status"] == "RUNNING"
    again = social_leads.start_scan_job(home, "facebook")
    assert again["id"] == job["id"], "a second click joins the running scan"

    gate.set()
    done = _wait(home, job["id"], lambda j: j["status"] == "COMPLETED")
    assert [s["step"] for s in done["progress"]][-1].startswith("Xong: 3 lead mới")


def test_logged_out_scan_pauses_for_login(home, monkeypatch):
    def logged_out(*a, **k):
        raise FacebookLoginRequired("Profile Facebook chưa đăng nhập")

    opened = []
    monkeypatch.setattr("tini.services.scanners.worker.process_scan_job", logged_out)
    monkeypatch.setattr(login, "start", lambda ch: opened.append(ch) or {"state": "waiting"})
    job = social_leads.start_scan_job(home, "facebook")
    paused = _wait(home, job["id"], lambda j: j["status"] == "LOGIN_REQUIRED")
    assert opened == ["facebook"]
    assert "đăng nhập" in paused["progress"][-1]["step"]


def test_cancel_stops_a_running_scan_even_inside_a_per_source_except(home, monkeypatch):
    """Scanners skip a failing source with `except Exception` and go on; a cancel
    must still get out, so ScanCancelled is a BaseException."""
    sources_tried = []

    def slow_job(conn, job_id, channel_id, limit=20, report=None, publish=None):
        for source in range(50):
            try:
                sources_tried.append(source)
                report(f"Đang đọc nguồn {source}")
                time.sleep(0.02)
            except Exception:   # the per-source guard every scanner has
                continue
        return 0

    monkeypatch.setattr("tini.services.scanners.worker.process_scan_job", slow_job)
    job = social_leads.start_scan_job(home, "facebook")
    _wait(home, job["id"], lambda j: len(j["progress"]) >= 3)
    conn = connect(home)
    social_leads.cancel_scan_job(conn, job["id"])
    conn.close()
    done = _wait(home, job["id"], lambda j: j["status"] == "CANCELLED")
    assert done["progress"][-1]["step"] == "Đã huỷ"
    assert len(sources_tried) < 50, "the cancel was swallowed and the scan ran to the end"


def test_cancel_a_scan_waiting_for_login(home, monkeypatch):
    def logged_out(*a, **k):
        raise FacebookLoginRequired("Profile Facebook chưa đăng nhập")

    monkeypatch.setattr("tini.services.scanners.worker.process_scan_job", logged_out)
    monkeypatch.setattr(login, "start", lambda ch: {"state": "waiting"})
    job = social_leads.start_scan_job(home, "facebook")
    _wait(home, job["id"], lambda j: j["status"] == "LOGIN_REQUIRED")
    conn = connect(home)
    assert social_leads.cancel_scan_job(conn, job["id"])["status"] == "CANCELLED"
    conn.close()
