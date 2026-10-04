"""DETERMINISTIC EVAL — a logged-out scan opens the login window, not an error.

Clicking Quét with a logged-out Facebook profile used to end in "Có lỗi xảy ra:
... Chạy `tini connect facebook`". Now the scan answers login_required and the
server starts the interactive login itself; the page polls and re-scans.
"""

import threading
import time

from tini.db import connect
from tini.ops import social_leads
from tini.services.scanners import login
from tini.services.scanners.facebook import FacebookLoginRequired


def test_logged_out_scan_starts_login_instead_of_failing(tmp_path, monkeypatch):
    conn = connect(tmp_path)

    def logged_out(*a, **k):
        raise FacebookLoginRequired("Profile Facebook chưa đăng nhập")

    started = []
    monkeypatch.setattr("tini.services.scanners.worker.process_scan_job", logged_out)
    monkeypatch.setattr(login, "start", lambda ch: started.append(ch) or {"state": "waiting"})
    out = social_leads.trigger_scan_job(conn, "facebook")
    assert out["status"] == "login_required"
    assert started == ["facebook"]


def test_login_runs_once_and_reports_the_outcome(monkeypatch):
    gate, calls = threading.Event(), []

    def fake_connect():
        calls.append(1)
        gate.wait(2)

    monkeypatch.setattr(login, "_connector", lambda ch: fake_connect)
    monkeypatch.setattr(login, "_state", {})
    assert login.start("facebook")["state"] == "waiting"
    assert login.start("facebook")["state"] == "waiting", "a second click must not open a second window"
    gate.set()
    for _ in range(100):
        if login.status("facebook")["state"] != "waiting":
            break
        time.sleep(0.01)
    assert login.status("facebook")["state"] == "connected"
    assert len(calls) == 1


def test_failed_login_says_why(monkeypatch):
    def closed():
        raise RuntimeError("Cửa sổ đã bị đóng trước khi đăng nhập Facebook xong")

    monkeypatch.setattr(login, "_connector", lambda ch: closed)
    monkeypatch.setattr(login, "_state", {})
    login.start("facebook")
    for _ in range(100):
        if login.status("facebook")["state"] != "waiting":
            break
        time.sleep(0.01)
    assert login.status("facebook") == {"state": "failed",
                                        "message": "Cửa sổ đã bị đóng trước khi đăng nhập Facebook xong"}
