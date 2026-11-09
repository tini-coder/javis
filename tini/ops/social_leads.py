"""Backend operations & API helpers for Social Lead Scanner."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

from tini import tenancy
from tini.services.contacts import convert_won_leads
from tini.services.lead_scoring import score_lead_intent
from tini.services.scanners.base import LoginRequired
from tini.services.scanners.facebook import FacebookScanner
from tini.services.scanners.threads import ThreadsScanner
from tini.services.scanners.tiktok import TikTokScanner


# What the Scan page offers. Edit these two sets to change it; nothing is deleted from the database.
HIDDEN_CHANNELS = {"google_maps"}            # no scanner exists, so a card could only fail
DISABLED_CHANNELS = {"linkedin", "tiktok"}   # scanners exist but are switched off for now


def scan_blocked_reason(channel_id: str) -> Optional[str]:
    """Why this channel cannot be scanned right now, or None when it can."""
    if channel_id in HIDDEN_CHANNELS:
        return f"Kênh '{channel_id}' không còn được hỗ trợ quét"
    if channel_id in DISABLED_CHANNELS:
        return f"Kênh '{channel_id}' đang tạm tắt"
    return None


def get_social_channels_summary(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Fetch all channel cards summary data for the dashboard with real dynamic lead counts."""
    rows = conn.execute("SELECT * FROM social_channels ORDER BY id ASC").fetchall()
    result = []
    for r in rows:
        ch = dict(r)
        ch_id = ch["id"]
        if ch_id in HIDDEN_CHANNELS:
            continue
        ch["disabled"] = ch_id in DISABLED_CHANNELS
        
        # Calculate real lead count for channel dynamically from social_leads table
        total_leads = conn.execute(
            "SELECT COUNT(*) FROM social_leads WHERE channel_id = ?",
            (ch_id,)
        ).fetchone()[0] or 0
        
        leads_7d = conn.execute(
            "SELECT COUNT(*) FROM social_leads WHERE channel_id = ? AND (posted_at >= datetime('now', '-7 days') OR posted_at IS NULL OR posted_at = '')",
            (ch_id,)
        ).fetchone()[0] or 0

        ch["total_leads"] = total_leads
        ch["leads_added_7d"] = leads_7d
        ch["growth_7d_percent"] = round((leads_7d / total_leads * 100), 1) if total_leads > 0 else 0.0

        # Get active segment tags with real dynamic lead counts from social_leads
        seg_rows = conn.execute(
            "SELECT id, name FROM lead_segments WHERE channel_id = ?",
            (ch_id,)
        ).fetchall()
        
        segments = []
        for s in seg_rows:
            seg_dict = dict(s)
            seg_cnt = conn.execute(
                "SELECT COUNT(*) FROM social_leads WHERE segment_id = ?",
                (seg_dict["id"],)
            ).fetchone()[0] or 0
            seg_dict["lead_count"] = seg_cnt
            segments.append(seg_dict)
        
        segments.sort(key=lambda x: x["lead_count"], reverse=True)
        # Latest job: lets the page resume showing a scan after a reload, and
        # say how the last one ended without a popup.
        ch["last_job"] = _job_row(conn.execute(
            "SELECT * FROM scan_jobs WHERE channel_id = ? ORDER BY id DESC LIMIT 1", (ch_id,)).fetchone())
        ch["segments"] = segments
        ch["active_segments_count"] = len(segments)
        ch["active_campaigns_count"] = len(segments)

        # Get 24-hour activity distribution
        act_rows = conn.execute(
            "SELECT hour_of_day, lead_count FROM hourly_lead_activity WHERE channel_id = ? ORDER BY hour_of_day ASC",
            (ch_id,)
        ).fetchall()
        ch["hourly_activity"] = [r["lead_count"] for r in act_rows] or [0] * 24

        result.append(ch)
    return result


def trigger_scan_job(conn: sqlite3.Connection, channel_id: str) -> Dict[str, Any]:
    """Execute an immediate manual scan job for the given channel ('Quét ngay')."""
    blocked = scan_blocked_reason(channel_id)
    if blocked:
        return {"status": "disabled", "channel_id": channel_id, "error": blocked}
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        "INSERT INTO scan_jobs (channel_id, trigger_type, status, started_at) VALUES (?, 'MANUAL', 'RUNNING', ?)",
        (channel_id, now_str)
    )
    job_id = cur.lastrowid
    conn.commit()

    try:
        from tini.services.scanners.worker import process_scan_job
        new_count = process_scan_job(conn, job_id, channel_id, limit=30)
        job = conn.execute(
            "SELECT status, error_message FROM scan_jobs WHERE id = ?", (job_id,)
        ).fetchone()
        job_status = job["status"] if job else "COMPLETED"

        return {
            "status": "partial" if job_status == "PARTIAL" else "success",
            "job_id": job_id,
            "channel_id": channel_id,
            "leads_found": new_count,
            "scanned_at": now_str,
            "error": job["error_message"] if job and job["error_message"] else "",
        }
    except LoginRequired as exc:
        # Logged out: open the login window now instead of only reporting it.
        # The page polls /api/social-leads/login-status and re-scans when done.
        from tini.services.scanners import login
        return {"status": "login_required", "job_id": job_id, "channel_id": channel_id,
                "error": str(exc), "login": login.start(channel_id)}
    except Exception as exc:
        return {
            "status": "error",
            "job_id": job_id,
            "error": str(exc)
        }


# --- background scans (the dashboard's "Quét ngay") ---------------------------
# A scan takes 30-60s. Running it inside the HTTP request left the page with no
# sign of life, so people walked away. The dashboard now starts the job on a
# thread and polls get_scan_job(); every step lands in scan_jobs.progress.

ACTIVE = ("RUNNING", "LOGIN_REQUIRED")
# (tenant, job_id) -> set by cancel_scan_job(); job ids are per tenant database
_cancel: dict[tuple[str | None, int], "threading.Event"] = {}


class ScanCancelled(BaseException):
    """Raised from the progress reporter once the user pressed cancel. A
    BaseException on purpose: scanners skip a failing source with `except
    Exception` and carry on, which must not swallow a cancel."""


def _job_row(row: sqlite3.Row | None) -> Dict[str, Any] | None:
    if row is None:
        return None
    job = dict(row)
    job["progress"] = json.loads(job.get("progress") or "[]")
    job["items"] = json.loads(job.get("items") or "[]")
    return job


def get_scan_job(conn: sqlite3.Connection, job_id: int) -> Dict[str, Any] | None:
    return _job_row(conn.execute("SELECT * FROM scan_jobs WHERE id = ?", (job_id,)).fetchone())


def _report(conn: sqlite3.Connection, job_id: int, step: str) -> None:
    row = conn.execute("SELECT progress FROM scan_jobs WHERE id = ?", (job_id,)).fetchone()
    steps = json.loads((row["progress"] if row else None) or "[]")
    steps.append({"at": datetime.now().strftime("%H:%M:%S"), "step": step})
    conn.execute("UPDATE scan_jobs SET progress = ? WHERE id = ?",
                 (json.dumps(steps[-40:], ensure_ascii=False), job_id))
    conn.commit()


def cancel_scan_job(conn: sqlite3.Connection, job_id: int) -> Dict[str, Any] | None:
    """Stop a scan. A running one stops at its next reported step (its browser
    closes on the way out); one with no live thread — waiting for a login, or
    orphaned by a restart — is closed here and now."""
    job = get_scan_job(conn, job_id)
    if job is None or job["status"] not in ACTIVE:
        return job
    event = _cancel.get((tenancy.current(), job_id))
    if event is not None and job["status"] == "RUNNING":
        event.set()
        _report(conn, job_id, "Đang huỷ...")
    else:
        conn.execute("UPDATE scan_jobs SET status = 'CANCELLED', completed_at = datetime('now') "
                     "WHERE id = ?", (job_id,))
        _report(conn, job_id, "Đã huỷ")
    return get_scan_job(conn, job_id)


def start_scan_job(home, channel_id: str) -> Dict[str, Any]:
    """Start a scan on a background thread and return its job row at once. A
    channel already scanning returns that job instead of starting a second."""
    from tini.db import connect

    blocked = scan_blocked_reason(channel_id)
    if blocked:
        raise ValueError(blocked)

    conn = connect(home)
    try:
        running = conn.execute(
            "SELECT * FROM scan_jobs WHERE channel_id = ? AND status = 'RUNNING' "
            "AND started_at >= datetime('now', '-15 minutes') ORDER BY id DESC LIMIT 1",
            (channel_id,)).fetchone()
        if running:
            return _job_row(running)
        job_id = conn.execute(
            "INSERT INTO scan_jobs (channel_id, trigger_type, status, started_at, progress) "
            "VALUES (?, 'MANUAL', 'RUNNING', datetime('now'), '[]')", (channel_id,)).lastrowid
        conn.commit()
        _report(conn, job_id, "Bắt đầu quét")
        job = get_scan_job(conn, job_id)
    finally:
        conn.close()

    cancelled = _cancel.setdefault((tenancy.current(), job_id), threading.Event())

    def work() -> None:
        from tini.services.scanners.worker import process_scan_job

        wconn = connect(home)   # a sqlite handle belongs to the thread that opened it

        def report(step: str) -> None:
            # Every step is a cancel point: scanners report often (each batch of
            # posts read), so a cancel lands within seconds.
            if cancelled.is_set():
                raise ScanCancelled()
            _report(wconn, job_id, step)

        def publish(items: list) -> None:
            wconn.execute("UPDATE scan_jobs SET items = ? WHERE id = ?",
                          (json.dumps(items, ensure_ascii=False), job_id))
            wconn.commit()

        try:
            process_scan_job(wconn, job_id, channel_id, limit=30, report=report, publish=publish)
        except ScanCancelled:
            wconn.execute("UPDATE scan_jobs SET status = 'CANCELLED', completed_at = datetime('now') "
                          "WHERE id = ?", (job_id,))
            _report(wconn, job_id, "Đã huỷ")
        except LoginRequired as exc:
            from tini.services.scanners import login
            login.start(channel_id)
            wconn.execute("UPDATE scan_jobs SET status = 'LOGIN_REQUIRED', error_message = ? WHERE id = ?",
                          (str(exc), job_id))
            _report(wconn, job_id, "Cần đăng nhập: đã mở cửa sổ đăng nhập trên máy này")
        except Exception as exc:  # noqa: BLE001 — worker already marked the job FAILED
            _report(wconn, job_id, f"Lỗi: {str(exc)[:200]}")
        finally:
            _cancel.pop((tenancy.current(), job_id), None)
            wconn.close()

    tenancy.spawn(work, name=f"scan-{channel_id}")  # carries the request's tenant
    return job


def get_channel_leads(conn: sqlite3.Connection, channel_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieve collected leads, optionally filtered by channel."""
    if channel_id and channel_id != "all":
        rows = conn.execute(
            """SELECT l.*, s.name as segment_name 
               FROM social_leads l 
               LEFT JOIN lead_segments s ON l.segment_id = s.id 
               WHERE l.channel_id = ? ORDER BY l.id DESC LIMIT ?""",
            (channel_id, limit)
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT l.*, s.name as segment_name 
               FROM social_leads l 
               LEFT JOIN lead_segments s ON l.segment_id = s.id 
               ORDER BY l.id DESC LIMIT ?""",
            (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_crm_lead_stats(conn: sqlite3.Connection) -> Dict[str, int]:
    """The KPI tiles' numbers, counted from real leads only: the mock-up rows flagged is_demo are left out."""
    def count(status: str | None = None) -> int:
        sql = "SELECT COUNT(*) FROM social_leads WHERE COALESCE(is_demo, 0) = 0"
        args: tuple = ()
        if status:
            sql += " AND status = ?"
            args = (status,)
        return conn.execute(sql, args).fetchone()[0] or 0

    return {
        "total": count(),
        "new": count("NEW"),
        "contacted": count("CONTACTED"),
        "responded": count("RESPONDED"),
        "won": count("WON"),
    }


def get_sidebar_counts(conn: sqlite3.Connection) -> Dict[str, int]:
    """The three numbers beside Scan / Lead / Contact in the sidebar, in one query. Same rules as
    the pages: real leads only (no is_demo) and real contacts only (sample contacts are left out)."""
    row = conn.execute(
        """SELECT (SELECT COUNT(*) FROM social_leads WHERE COALESCE(is_demo, 0) = 0),
                  (SELECT COUNT(*) FROM social_leads WHERE COALESCE(is_demo, 0) = 0 AND status = 'NEW'),
                  (SELECT COUNT(*) FROM contacts WHERE is_demo = 0)""").fetchone()
    return {"leads": row[0], "new": row[1], "contacts": row[2]}


def update_lead_status(conn: sqlite3.Connection, lead_id: int, new_status: str) -> bool:
    """Update lead CRM status (NEW, CONTACTED, RESPONDED, WON, CANCELLED)."""
    conn.execute("UPDATE social_leads SET status = ? WHERE id = ?", (new_status, lead_id))
    conn.commit()
    if new_status == "WON":
        convert_won_leads(conn)  # a won lead becomes a contact
    return True


def delete_lead(conn: sqlite3.Connection, lead_id: int) -> bool:
    """Permanently delete one CRM lead and report whether it existed."""
    conn.execute("UPDATE contacts SET source_lead_id = NULL WHERE source_lead_id = ?", (lead_id,))
    cursor = conn.execute("DELETE FROM social_leads WHERE id = ?", (lead_id,))
    conn.commit()
    return cursor.rowcount > 0


def update_channel_config(
    conn: sqlite3.Connection,
    channel_id: str,
    target_keywords: List[str],
    target_sources: List[str],
) -> bool:
    """Update target keywords and target sources for a social channel."""
    kw_json = json.dumps(target_keywords, ensure_ascii=False)
    src_json = json.dumps(target_sources, ensure_ascii=False)
    conn.execute(
        "UPDATE social_channels SET target_keywords = ?, target_sources = ? WHERE id = ?",
        (kw_json, src_json, channel_id)
    )
    conn.commit()
    return True


