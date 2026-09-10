"""Background ScanJob worker processing Crawlee/Playwright scanning pipelines."""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from typing import Dict, List, Type

from tini.db import connect
from tini.services.lead_scoring import score_lead_intent
from tini.services.scanners.base import BaseSocialScanner, RawLead
from tini.services.scanners.facebook import FacebookScanner
from tini.services.scanners.threads import ThreadsScanner
from tini.services.scanners.tiktok import TikTokScanner

logger = logging.getLogger(__name__)

SCANNER_REGISTRY: Dict[str, Type[BaseSocialScanner]] = {
    "facebook": FacebookScanner,
    "threads": ThreadsScanner,
    "tiktok": TikTokScanner,
}


def process_scan_job(
    conn: sqlite3.Connection,
    job_id: int,
    channel_id: str,
    limit: int = 20,
) -> int:
    """Execute a scanning job, process leads through intent scoring, and persist to DB."""
    logger.info(f"Starting ScanJob #{job_id} for channel '{channel_id}'...")

    # Update job status to RUNNING
    conn.execute(
        "UPDATE scan_jobs SET status = 'RUNNING', started_at = datetime('now') WHERE id = ?",
        (job_id,),
    )
    conn.commit()

    try:
        # Get target keywords and segments for channel
        ch_row = conn.execute(
            "SELECT target_keywords, target_sources FROM social_channels WHERE id = ?",
            (channel_id,),
        ).fetchone()

        keywords: List[str] = []
        source_urls: List[str] = []
        if ch_row:
            import json
            try:
                keywords = json.loads(ch_row["target_keywords"] or "[]")
                source_urls = json.loads(ch_row["target_sources"] or "[]")
            except Exception:
                pass

        if not keywords:
            keywords = ["phần mềm", "CRM", "Lead Scanner", "AI", "Website"]

        # Select scanner adapter
        scanner_cls = SCANNER_REGISTRY.get(channel_id, FacebookScanner)
        scanner = scanner_cls()

        # Run scanner pipeline (Crawlee + Playwright or fallback)
        raw_leads: List[RawLead] = scanner.scan_channel(
            keywords=keywords,
            source_urls=source_urls,
            limit=limit,
        )

        inserted_count = 0
        current_hour = datetime.now().hour

        for r_lead in raw_leads:
            # Deduplication check by external_post_id & author
            exists = conn.execute(
                "SELECT COUNT(*) FROM social_leads WHERE external_post_id = ? AND channel_id = ?",
                (r_lead.external_post_id, channel_id),
            ).fetchone()[0]

            if exists > 0:
                continue

            # Run intent scoring
            scored = score_lead_intent(r_lead.content_snippet)
            phone = r_lead.phone_number or scored.phone_number
            email = r_lead.email or scored.email

            # Get default segment ID if any
            seg_row = conn.execute(
                "SELECT id FROM lead_segments WHERE channel_id = ? LIMIT 1",
                (channel_id,),
            ).fetchone()
            segment_id = seg_row["id"] if seg_row else None

            conn.execute(
                """INSERT INTO social_leads 
                   (channel_id, segment_id, external_post_id, external_author_id, author_name, 
                    author_profile_url, post_url, content_snippet, ai_reason, phone_number, email, 
                    intent_score, intent_level, status, posted_at, scanned_at) 
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'NEW', datetime('now'), datetime('now'))""",
                (
                    channel_id,
                    segment_id,
                    r_lead.external_post_id,
                    r_lead.external_author_id,
                    r_lead.author_name,
                    r_lead.author_profile_url,
                    r_lead.post_url,
                    r_lead.content_snippet,
                    scored.ai_reason,
                    phone,
                    email,
                    scored.intent_score,
                    scored.intent_level,
                ),
            )
            inserted_count += 1

        # Update channel metrics
        if inserted_count > 0:
            conn.execute(
                """UPDATE social_channels 
                   SET total_leads = total_leads + ?, 
                       leads_added_7d = leads_added_7d + ?, 
                       last_scanned_at = datetime('now') 
                   WHERE id = ?""",
                (inserted_count, inserted_count, channel_id),
            )

            # Update hourly activity
            conn.execute(
                """INSERT INTO hourly_lead_activity (channel_id, hour_of_day, lead_count) 
                   VALUES (?, ?, ?) 
                   ON CONFLICT(channel_id, hour_of_day) DO UPDATE SET 
                   lead_count = lead_count + excluded.lead_count, updated_at = datetime('now')""",
                (channel_id, current_hour, inserted_count),
            )

        # Complete job
        conn.execute(
            """UPDATE scan_jobs 
               SET status = 'COMPLETED', leads_found_count = ?, completed_at = datetime('now') 
               WHERE id = ?""",
            (inserted_count, job_id),
        )
        conn.commit()
        logger.info(f"ScanJob #{job_id} completed successfully. {inserted_count} new leads added.")
        return inserted_count

    except Exception as err:
        logger.error(f"ScanJob #{job_id} failed: {err}")
        conn.execute(
            "UPDATE scan_jobs SET status = 'FAILED', error_message = ? WHERE id = ?",
            (str(err), job_id),
        )
        conn.commit()
        raise
