"""Backend operations & API helpers for Social Lead Scanner."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

from tini.services.lead_scoring import score_lead_intent
from tini.services.scanners.base import LoginRequired
from tini.services.scanners.facebook import FacebookScanner
from tini.services.scanners.threads import ThreadsScanner
from tini.services.scanners.tiktok import TikTokScanner


def get_social_channels_summary(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Fetch all channel cards summary data for the dashboard with real dynamic lead counts."""
    rows = conn.execute("SELECT * FROM social_channels ORDER BY id ASC").fetchall()
    result = []
    for r in rows:
        ch = dict(r)
        ch_id = ch["id"]
        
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
    """Calculate the 5 KPI summary numbers for CRM Lead Management top tiles directly from actual DB rows."""
    total = conn.execute("SELECT COUNT(*) FROM social_leads").fetchone()[0] or 0
    new_count = conn.execute("SELECT COUNT(*) FROM social_leads WHERE status = 'NEW'").fetchone()[0] or 0
    contacted = conn.execute("SELECT COUNT(*) FROM social_leads WHERE status = 'CONTACTED'").fetchone()[0] or 0
    responded = conn.execute("SELECT COUNT(*) FROM social_leads WHERE status = 'RESPONDED'").fetchone()[0] or 0
    won = conn.execute("SELECT COUNT(*) FROM social_leads WHERE status = 'WON'").fetchone()[0] or 0

    return {
        "total": total,
        "new": new_count,
        "contacted": contacted,
        "responded": responded,
        "won": won,
    }


def update_lead_status(conn: sqlite3.Connection, lead_id: int, new_status: str) -> bool:
    """Update lead CRM status (NEW, CONTACTED, RESPONDED, WON, CANCELLED)."""
    conn.execute("UPDATE social_leads SET status = ? WHERE id = ?", (new_status, lead_id))
    conn.commit()
    return True


def delete_lead(conn: sqlite3.Connection, lead_id: int) -> bool:
    """Permanently delete one CRM lead and report whether it existed."""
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


