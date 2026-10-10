"""Background ScanJob worker processing Crawlee/Playwright scanning pipelines."""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime
from typing import Dict, List, Type

from tini.db import connect
from tini.services.lead_intent import score_lead
from tini.services.lead_scoring import LEARNER_KEYWORDS, is_vietnamese
from tini.services.scanners.base import BaseSocialScanner, RawLead
from tini.services.scanners.facebook import FacebookScanner
from tini.services.scanners.feeds import GitHubScanner, HackerNewsScanner, RssScanner
from tini.services.scanners.linkedin import LinkedInScanner
from tini.services.scanners.threads import ThreadsScanner
from tini.services.scanners.tiktok import TikTokScanner

logger = logging.getLogger(__name__)

SCANNER_REGISTRY: Dict[str, Type[BaseSocialScanner]] = {
    "facebook": FacebookScanner,
    "linkedin": LinkedInScanner,
    "threads": ThreadsScanner,
    "tiktok": TikTokScanner,
    # Public feeds and APIs: no login, nothing to get banned (scanners/feeds.py).
    "rss": RssScanner,
    "hn": HackerNewsScanner,
    "github": GitHubScanner,
}


def process_scan_job(
    conn: sqlite3.Connection,
    job_id: int,
    channel_id: str,
    limit: int = 20,
    report=None,
    publish=None,
) -> int:
    """Execute a scanning job, process leads through intent scoring, and persist to DB.
    `report(step)` receives human-readable progress ("Đã đọc 12/30 bài") as it happens.
    `publish(items)` receives the scan's records for the live feed on #crm/scan: each one
    first as "found", then "qualified" (HIGH intent), "rejected" or "skipped" once scored."""
    report = report or (lambda step: None)
    publish = publish or (lambda items: None)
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
            keywords = list(LEARNER_KEYWORDS)

        # Select scanner adapter
        scanner_cls = SCANNER_REGISTRY.get(channel_id)
        if scanner_cls is None:
            raise RuntimeError(f"No scanner configured for channel '{channel_id}'")
        scanner = scanner_cls()
        scanner.progress = report   # scanners that know their own steps narrate them
        report(f"Nguồn: {len(source_urls) or 'tìm theo'} {'nguồn' if source_urls else 'từ khóa'}"
               f" · {len(keywords)} từ khóa")

        # Run scanner pipeline (Crawlee + Playwright or fallback)
        raw_leads: List[RawLead] = scanner.scan_channel(
            keywords=keywords,
            source_urls=source_urls,
            limit=limit,
        )

        items = []
        for r_lead in raw_leads:   # every record appears before any is scored
            items.append({"author": r_lead.author_name, "snippet": r_lead.content_snippet[:240],
                          "url": r_lead.post_url, "state": "found"})
            publish(items)
        report(f"Đã thu {len(raw_leads)} kết quả khớp từ khóa, đang chấm điểm và lưu")
        inserted_count = 0
        duplicates = 0
        current_hour = datetime.now().hour

        not_vietnamese = 0
        def verdict(i: int, state: str, **extra) -> None:
            items[i].update(state=state, **extra)
            publish(items)

        for i, r_lead in enumerate(raw_leads):
            if not is_vietnamese(r_lead.content_snippet):
                not_vietnamese += 1   # the audience is the Vietnamese market
                verdict(i, "skipped", reason="không phải tiếng Việt")
                continue
            if channel_id in {"facebook", "linkedin"} and not r_lead.raw_metadata.get("source_verified"):
                raise RuntimeError(f"{channel_id.title()} scanner returned an unverified result")

            # Deduplication check by external_post_id & author
            exists = conn.execute(
                "SELECT COUNT(*) FROM social_leads WHERE external_post_id = ? AND channel_id = ?",
                (r_lead.external_post_id, channel_id),
            ).fetchone()[0]

            if exists > 0:
                duplicates += 1
                verdict(i, "skipped", reason="đã có từ trước")
                continue

            # Run intent scoring
            scored = score_lead(r_lead.content_snippet)
            phone = r_lead.phone_number or scored.phone_number
            email = r_lead.email or scored.email
            posted_at = r_lead.posted_at.isoformat() if r_lead.posted_at else None
            source_metadata = json.dumps(r_lead.raw_metadata, ensure_ascii=False)
            source_verified = int(bool(r_lead.raw_metadata.get("source_verified")))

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
                    intent_score, intent_level, status, posted_at, scanned_at,
                    source_verified, source_metadata, is_demo)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'NEW', ?, datetime('now'), ?, ?, 0)""",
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
                    posted_at,
                    source_verified,
                    source_metadata,
                ),
            )
            inserted_count += 1
            # Every new lead is saved; only HIGH intent stays on the live feed.
            verdict(i, "qualified" if scored.intent_level == "HIGH" else "rejected",
                    score=scored.intent_score, level=scored.intent_level, reason=scored.ai_reason[:160])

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

        source_errors = getattr(scanner, "last_errors", [])
        source_diagnostics = list(getattr(scanner, "last_scan_diagnostics", []))
        if raw_leads:
            # "0 new" is ambiguous on its own: nothing matched, or all already saved?
            source_diagnostics.append(f"{len(raw_leads)} matched, {duplicates} already saved, "
                                      f"{inserted_count} new")
            if not_vietnamese:
                source_diagnostics.append(f"{not_vietnamese} bỏ qua vì không phải tiếng Việt")
        job_status = "PARTIAL" if source_errors else "COMPLETED"
        report(f"Xong: {inserted_count} lead mới, {duplicates} đã có từ trước")

        # Complete job
        conn.execute(
            """UPDATE scan_jobs 
               SET status = ?, leads_found_count = ?, error_message = ?, completed_at = datetime('now')
               WHERE id = ?""",
            (job_status, inserted_count, " | ".join(source_errors + source_diagnostics)[:1000], job_id),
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
