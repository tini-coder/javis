"""Unit tests for Social Lead Scanner (DB, Scanners, AI Lead Scoring, API)."""

import pytest
import sqlite3
from pathlib import Path
from tini.db import connect
from tini.ops.social_leads import (
    get_social_channels_summary,
    trigger_scan_job,
    get_channel_leads,
)
from tini.services.lead_scoring import score_lead_intent, extract_contact_info
from tini.services.scanners.facebook import FacebookScanner
from tini.services.scanners.threads import ThreadsScanner
from tini.services.scanners.tiktok import TikTokScanner


@pytest.fixture
def temp_db(tmp_path: Path) -> sqlite3.Connection:
    return connect(tmp_path)


def test_db_seeding(temp_db: sqlite3.Connection):
    """Verify that social channels, lead segments, and hourly activity seed correctly."""
    summary = get_social_channels_summary(temp_db)
    assert len(summary) >= 3

    channel_ids = [c["id"] for c in summary]
    assert "facebook" in channel_ids
    assert "threads" in channel_ids
    assert "tiktok" in channel_ids

    fb = next(c for c in summary if c["id"] == "facebook")
    assert fb["total_leads"] >= 0
    assert len(fb["segments"]) >= 3
    assert len(fb["hourly_activity"]) == 24


def test_lead_scoring_and_regex():
    """Verify phone and email extraction and AI intent scoring."""
    sample_text = "Cần tìm căn hộ Vinhomes 2PN, chính chủ sđt 0903123456 hoặc email test@example.com, cho xin báo giá!"
    phone, email = extract_contact_info(sample_text)
    assert phone == "0903123456"
    assert email == "test@example.com"

    result = score_lead_intent(sample_text)
    assert result.phone_number == "0903123456"
    assert result.email == "test@example.com"
    assert result.intent_score >= 75
    assert result.intent_level == "HIGH"


def test_scanners():
    """Verify scanner adapters return valid raw leads."""
    fb_scanner = FacebookScanner()
    fb_leads = fb_scanner.scan_channel(keywords=["cần mua phần mềm"], source_urls=[])
    assert len(fb_leads) > 0
    assert fb_leads[0].channel_id == "facebook"
    assert fb_leads[0].source_type in ["POST", "COMMENT"]

    th_scanner = ThreadsScanner()
    th_leads = th_scanner.scan_channel(keywords=["marketing"], source_urls=[])
    assert len(th_leads) > 0
    assert th_leads[0].channel_id == "threads"

    tt_scanner = TikTokScanner()
    tt_leads = tt_scanner.scan_channel(keywords=["gia dụng"], source_urls=[])
    assert len(tt_leads) > 0
    assert tt_leads[0].channel_id == "tiktok"


def test_trigger_scan_job(temp_db: sqlite3.Connection):
    """Verify triggering manual scan job ('Quét ngay') via Crawlee/worker pipeline."""
    res = trigger_scan_job(temp_db, "facebook")
    assert res["status"] == "success"
    assert res["leads_found"] > 0

    leads = get_channel_leads(temp_db, "facebook")
    assert len(leads) >= res["leads_found"]
    assert leads[0]["channel_id"] == "facebook"
    assert "ai_reason" in leads[0]


def test_worker_deduplication(temp_db: sqlite3.Connection):
    """Verify scan job worker deduplication does not insert duplicate external_post_id."""
    from tini.services.scanners.worker import process_scan_job
    
    # Run scan job once
    c1 = process_scan_job(temp_db, job_id=991, channel_id="facebook", limit=5)
    total_after_first = temp_db.execute("SELECT COUNT(*) FROM social_leads WHERE channel_id = 'facebook'").fetchone()[0]

    # Run scan job again with same post IDs
    c2 = process_scan_job(temp_db, job_id=992, channel_id="facebook", limit=5)
    total_after_second = temp_db.execute("SELECT COUNT(*) FROM social_leads WHERE channel_id = 'facebook'").fetchone()[0]

    assert c2 == 0 or total_after_second == total_after_first

