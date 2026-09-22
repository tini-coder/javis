"""Unit tests for Social Lead Scanner (DB, Scanners, AI Lead Scoring, API)."""

import sqlite3
from pathlib import Path

import pytest

from tests.fixtures.facebook_group import FACEBOOK_GROUP_COMMENT
from tests.fixtures.linkedin import LINKEDIN_POST_HTML
from tests.fixtures.threads import THREADS_POST_HTML
from tini.db import connect
from tini.ops.social_leads import (
    get_channel_leads,
    get_social_channels_summary,
    trigger_scan_job,
)
from tini.services.lead_scoring import extract_contact_info, score_lead_intent
from tini.services.scanners.facebook import (
    FacebookScanner,
    normalize_facebook_comment,
    normalize_facebook_post,
)
from tini.services.scanners.linkedin import LinkedInScanner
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

    with pytest.raises(RuntimeError, match="không tạo lead"):
        ThreadsScanner().scan_channel(keywords=["marketing"], source_urls=[])

    tt_scanner = TikTokScanner(searcher=lambda keywords, limit: [])
    assert tt_scanner.scan_channel(keywords=["gia dụng"], source_urls=[]) == []


def test_facebook_comment_normalization_requires_real_source_evidence():
    lead = normalize_facebook_comment(
        FACEBOOK_GROUP_COMMENT,
        ["CRM"],
        FACEBOOK_GROUP_COMMENT["group_url"],
    )

    assert lead is not None
    assert lead.external_post_id == "fb_comment_comment_987654321"
    assert lead.source_type == "COMMENT"
    assert lead.raw_metadata["comment_id"] == "comment_987654321"
    assert lead.raw_metadata["source_verified"] is True

    assert normalize_facebook_comment(
        {**FACEBOOK_GROUP_COMMENT, "comment_id": ""}, ["CRM"], FACEBOOK_GROUP_COMMENT["group_url"]
    ) is None


def test_facebook_group_post_normalization_requires_a_stable_post_source():
    record = {
        "post_id": "post_123456789",
        "author_id": "user_456",
        "author_name": "Nguyen Buyer",
        "content": "Cần tư vấn phần mềm CRM cho đội sales, xin báo giá.",
        "post_url": "https://www.facebook.com/groups/demo/posts/post_123456789",
    }

    lead = normalize_facebook_post(record, ["CRM"], "https://www.facebook.com/groups/demo")

    assert lead is not None
    assert lead.external_post_id == "fb_post_post_123456789"
    assert lead.source_type == "POST"
    assert lead.raw_metadata["source_verified"] is True
    assert normalize_facebook_post({**record, "post_id": ""}, ["CRM"], "https://www.facebook.com/groups/demo") is None


def test_worker_marks_empty_scans_with_source_errors_as_partial(temp_db: sqlite3.Connection, monkeypatch):
    from tini.services.scanners import worker

    class EmptyFacebookScanner:
        def __init__(self):
            self.last_errors = ["Facebook Group không tải được bài viết công khai"]
            self.last_scan_diagnostics = ["Facebook Group: observed posts=0, comments=0"]

        def scan_channel(self, keywords, source_urls, limit):
            return []

    monkeypatch.setitem(worker.SCANNER_REGISTRY, "facebook", EmptyFacebookScanner)

    job_id = temp_db.execute(
        "INSERT INTO scan_jobs (channel_id, trigger_type, status) VALUES ('facebook', 'MANUAL', 'PENDING')"
    ).lastrowid
    temp_db.commit()

    assert worker.process_scan_job(temp_db, job_id=job_id, channel_id="facebook") == 0
    job = temp_db.execute("SELECT status, error_message FROM scan_jobs WHERE id = ?", (job_id,)).fetchone()
    assert job["status"] == "PARTIAL"
    assert "observed posts=0" in job["error_message"]


def test_facebook_social_page_navigation_contract_is_present():
    root = Path(__file__).parents[1] / "tini" / "ops" / "static"
    index = (root / "index.html").read_text(encoding="utf-8")
    main = (root / "js" / "main.js").read_text(encoding="utf-8")
    views = (root / "js" / "views.js").read_text(encoding="utf-8")
    assert '<div class="grp">SOCIAL</div>' in index
    assert 'href="#crm/facebook"' in index
    assert '"crm/facebook":"SOCIAL — Facebook Group"' in main
    assert "facebook-page-container" in views
    assert "saveFacebookGroupConfig" in views
    assert "triggerFacebookGroupScan" in views


def test_social_card_uses_relative_update_time():
    views = Path(__file__).parents[1] / "tini" / "ops" / "static" / "js" / "views.js"
    source = views.read_text(encoding="utf-8")
    assert "function relativeTime(value)" in source
    assert 'return `${hours} giờ trước`' in source
    assert 'return `${Math.floor(hours / 24)} ngày trước`' in source
    assert "Cập nhật: ${esc(relativeTime(ch.last_scanned_at))}" in source


def test_tiktok_playwright_normalizes_only_verified_videos():
    scanner = TikTokScanner(searcher=lambda keywords, limit: [{
        "url": "https://www.tiktok.com/@company/video/1234567890",
        "description": "CRM cho doanh nghiệp",
        "author": "@company",
    }])
    leads = scanner.scan_channel(keywords=["CRM"], source_urls=[], limit=5)

    assert len(leads) == 1
    assert leads[0].external_post_id == "tiktok_1234567890"
    assert leads[0].post_url.endswith("/video/1234567890")
    assert leads[0].raw_metadata["provider"] == "tiktok_playwright"
    assert leads[0].raw_metadata["source_verified"] is True


def test_tiktok_playwright_block_error_does_not_fabricate():
    def blocked_searcher(keywords, limit):
        raise RuntimeError("TikTok yêu cầu đăng nhập hoặc CAPTCHA")

    with pytest.raises(RuntimeError, match="CAPTCHA"):
        TikTokScanner(searcher=blocked_searcher).scan_channel(["CRM"], [], 5)


def test_tiktok_playwright_deduplicates_and_respects_limit():
    result = {
        "url": "https://www.tiktok.com/@company/video/1234567890",
        "description": "CRM cho doanh nghiệp",
        "author": "@company",
    }
    scanner = TikTokScanner(searcher=lambda keywords, limit: [result, result])

    assert len(scanner.scan_channel(["CRM"], [], 1)) == 1


def test_tiktok_keyword_ui_hides_source_field_and_mentions_playwright_limits():
    views = Path(__file__).parents[1] / "tini" / "ops" / "static" / "js" / "views.js"
    source = views.read_text(encoding="utf-8")
    assert "const isKeywordSearch = isLinkedIn || isTikTok" in source
    assert "Playwright sẽ quét kết quả TikTok công khai theo từ khoá" in source
    assert "CAPTCHA" in source


def test_tiktok_playwright_filters_and_normalizes_result():
    scanner = TikTokScanner(searcher=lambda keywords, limit: [{
        "url": "https://www.tiktok.com/@company/video/1234567890",
        "description": "CRM cho doanh nghiệp",
        "author": "@company",
    }])

    leads = scanner.scan_channel(
        keywords=["CRM"],
        source_urls=[],
        limit=1,
    )

    assert len(leads) == 1
    assert leads[0].channel_id == "tiktok"
    assert leads[0].external_post_id == "tiktok_1234567890"
    assert leads[0].author_name == "@company"
    assert leads[0].post_url == "https://www.tiktok.com/@company/video/1234567890"
    assert "CRM" in leads[0].content_snippet
    assert leads[0].raw_metadata["matched_keyword"] == "CRM"


def test_tiktok_playwright_returns_no_lead_for_nonmatching_result():
    scanner = TikTokScanner(searcher=lambda keywords, limit: [{
        "url": "https://www.tiktok.com/@company/video/1234567890",
        "description": "CRM cho doanh nghiệp",
        "author": "@company",
    }])

    assert scanner.scan_channel(
        keywords=["unrelated"],
        source_urls=[],
    ) == []


def test_tiktok_playwright_keeps_search_result_when_caption_paraphrases_query():
    scanner = TikTokScanner(searcher=lambda keywords, limit: [{
        "url": "https://www.tiktok.com/@company/video/1234567890",
        "description": "Build automated workflows for a small business",
        "author": "@company",
        "matched_keyword": "AI Automation",
    }])

    leads = scanner.scan_channel(keywords=["AI Automation"], source_urls=[], limit=1)

    assert len(leads) == 1
    assert leads[0].raw_metadata["matched_keyword"] == "AI Automation"


def test_tiktok_worker_persists_playwright_provenance(temp_db: sqlite3.Connection, monkeypatch):
    from tini.services.scanners import worker

    class FixtureTikTokScanner(TikTokScanner):
        def __init__(self):
            super().__init__(searcher=lambda keywords, limit: [{
                "url": "https://www.tiktok.com/@company/video/1234567890",
                "description": "Tư vấn phần mềm CRM cho doanh nghiệp",
                "author": "@company",
            }])

    monkeypatch.setitem(worker.SCANNER_REGISTRY, "tiktok", FixtureTikTokScanner)
    temp_db.execute(
        "UPDATE social_channels SET target_keywords=?, target_sources=? WHERE id='tiktok'",
        ('["CRM"]', "[]"),
    )
    temp_db.commit()

    assert worker.process_scan_job(temp_db, job_id=997, channel_id="tiktok", limit=5) == 1
    lead = temp_db.execute(
        "SELECT external_post_id, post_url, source_verified, source_metadata, is_demo "
        "FROM social_leads WHERE external_post_id='tiktok_1234567890'"
    ).fetchone()
    assert lead["post_url"].endswith("/video/1234567890")
    assert lead["source_verified"] == 1
    assert '"provider": "tiktok_playwright"' in lead["source_metadata"]
    assert lead["is_demo"] == 0


def test_linkedin_scanner_preserves_observed_source_fields():
    scanner = LinkedInScanner(fetcher=lambda url: LINKEDIN_POST_HTML)

    leads = scanner.scan_channel(
        keywords=["CRM automation"],
        source_urls=["https://www.linkedin.com/posts/acme_activity-1234567890123456789-abcd"],
        limit=1,
    )

    assert len(leads) == 1
    lead = leads[0]
    assert lead.channel_id == "linkedin"
    assert lead.external_post_id == "linkedin_1234567890123456789"
    assert lead.author_name == "Acme Revenue Team"
    assert lead.post_url == "https://www.linkedin.com/posts/acme_activity-1234567890123456789-abcd"
    assert "CRM automation" in lead.content_snippet
    assert lead.raw_metadata["source_verified"] is True
    assert lead.raw_metadata["matched_keyword"] == "CRM automation"


def test_linkedin_scanner_returns_empty_for_nonmatching_source():
    scanner = LinkedInScanner(fetcher=lambda url: LINKEDIN_POST_HTML)

    assert scanner.scan_channel(
        keywords=["unrelated"],
        source_urls=["https://www.linkedin.com/posts/acme_activity-1234567890123456789-abcd"],
    ) == []


def test_linkedin_scanner_searches_by_keyword_without_source_urls():
    scanner = LinkedInScanner(searcher=lambda keyword, limit: [{
        "linkedin_url": "https://www.linkedin.com/in/marketing-lead",
        "name": "Marketing Lead",
        "headline": f"{keyword} manager",
    }])

    leads = scanner.scan_channel(keywords=["công ty marketing"], source_urls=[])

    assert len(leads) == 1
    assert leads[0].post_url == "https://www.linkedin.com/in/marketing-lead"
    assert leads[0].raw_metadata["matched_keyword"] == "công ty marketing"


def test_linkedin_scanner_reports_connector_failure_without_fabricating():
    def unavailable_searcher(keyword, limit):
        raise RuntimeError("LinkedIn connector chưa được cấu hình")

    scanner = LinkedInScanner(searcher=unavailable_searcher)

    with pytest.raises(RuntimeError, match="connector chưa được cấu hình"):
        scanner.scan_channel(keywords=["công ty marketing"], source_urls=[])


def test_linkedin_scanner_rejects_non_linkedin_and_missing_identity():
    scanner = LinkedInScanner(fetcher=lambda url: LINKEDIN_POST_HTML)

    with pytest.raises(RuntimeError, match="authorized LinkedIn URL"):
        scanner.scan_channel(keywords=["CRM"], source_urls=["https://example.com/posts/123456789"])

    missing_id = LINKEDIN_POST_HTML.replace(
        'content="1234567890123456789"',
        'content=""',
    ).replace("activity-1234567890123456789-abcd", "activity-no-id")
    missing_id_scanner = LinkedInScanner(fetcher=lambda url: missing_id)
    with pytest.raises(RuntimeError, match="stable post ID"):
        missing_id_scanner.scan_channel(
            keywords=["CRM"],
            source_urls=["https://www.linkedin.com/posts/acme_activity-no-id"],
        )


def test_linkedin_scanner_reports_partial_sources_without_fabricating():
    valid_url = "https://www.linkedin.com/posts/acme_activity-1234567890123456789-abcd"
    fetcher = lambda url: LINKEDIN_POST_HTML if url == valid_url else "<html></html>"
    scanner = LinkedInScanner(fetcher=fetcher)

    leads = scanner.scan_channel(
        keywords=["CRM"],
        source_urls=[valid_url, "https://www.linkedin.com/posts/acme_activity-9999999999999999999-abcd"],
        limit=2,
    )

    assert len(leads) == 1
    assert len(scanner.last_errors) == 1


def test_linkedin_scanner_respects_result_limit():
    urls = [
        "https://www.linkedin.com/posts/acme_activity-1234567890123456789-abcd",
        "https://www.linkedin.com/posts/acme_activity-9876543210987654321-abcd",
    ]
    scanner = LinkedInScanner(fetcher=lambda url: LINKEDIN_POST_HTML)

    assert len(scanner.scan_channel(keywords=["CRM"], source_urls=urls, limit=1)) == 1


def test_linkedin_worker_persists_verified_provenance_and_deduplicates(
    temp_db: sqlite3.Connection, monkeypatch
):
    from tini.services.scanners import worker

    class FixtureLinkedInScanner(LinkedInScanner):
        def __init__(self):
            super().__init__(fetcher=lambda url: LINKEDIN_POST_HTML)

    monkeypatch.setitem(worker.SCANNER_REGISTRY, "linkedin", FixtureLinkedInScanner)
    temp_db.execute(
        "UPDATE social_channels SET target_keywords=?, target_sources=? WHERE id='linkedin'",
        ('["CRM"]', '["https://www.linkedin.com/posts/acme_activity-1234567890123456789-abcd"]'),
    )
    temp_db.commit()

    assert worker.process_scan_job(temp_db, job_id=994, channel_id="linkedin", limit=5) == 1
    assert worker.process_scan_job(temp_db, job_id=995, channel_id="linkedin", limit=5) == 0
    lead = temp_db.execute(
        "SELECT channel_id, source_verified, source_metadata, is_demo, posted_at "
        "FROM social_leads WHERE external_post_id='linkedin_1234567890123456789'"
    ).fetchone()
    assert lead["channel_id"] == "linkedin"
    assert lead["source_verified"] == 1
    assert '"source_verified": true' in lead["source_metadata"]
    assert lead["is_demo"] == 0
    assert lead["posted_at"].startswith("2026-09-16T10:30:00")


def test_threads_worker_persists_verified_provenance_and_deduplicates(
    temp_db: sqlite3.Connection, monkeypatch
):
    from tini.services.scanners import worker

    class FixtureThreadsScanner(ThreadsScanner):
        def __init__(self):
            super().__init__(fetcher=lambda url: THREADS_POST_HTML)

    monkeypatch.setitem(worker.SCANNER_REGISTRY, "threads", FixtureThreadsScanner)
    temp_db.execute(
        "UPDATE social_channels SET target_keywords=?, target_sources=? WHERE id='threads'",
        ('["marketing"]', '["https://www.threads.net/@acme/post/post-123"]'),
    )
    temp_db.commit()

    assert worker.process_scan_job(temp_db, job_id=992, channel_id="threads", limit=5) == 1
    assert worker.process_scan_job(temp_db, job_id=993, channel_id="threads", limit=5) == 0
    lead = temp_db.execute(
        "SELECT channel_id, external_post_id, source_verified, source_metadata, is_demo "
        "FROM social_leads WHERE external_post_id='threads_post-123'"
    ).fetchone()
    assert lead["channel_id"] == "threads"
    assert lead["source_verified"] == 1
    assert '"provider": "threads_public_source"' in lead["source_metadata"]
    assert lead["is_demo"] == 0


def test_worker_does_not_fallback_unknown_channel_to_facebook(temp_db: sqlite3.Connection):
    from tini.services.scanners.worker import process_scan_job

    with pytest.raises(RuntimeError, match="No scanner configured"):
        process_scan_job(temp_db, job_id=996, channel_id="unknown", limit=1)


def test_linkedin_scanner_ui_contract_is_present():
    views = Path(__file__).parents[1] / "tini" / "ops" / "static" / "js" / "views.js"
    source = views.read_text(encoding="utf-8")
    assert 'result.status === "partial"' in source
    assert "source_verified" in source
    assert "Dữ liệu demo" in source
    assert "filterSocialChannel('linkedin')" in source
    assert "Xem nguồn" in source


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
    process_scan_job(temp_db, job_id=991, channel_id="facebook", limit=5)
    total_after_first = temp_db.execute("SELECT COUNT(*) FROM social_leads WHERE channel_id = 'facebook'").fetchone()[0]

    # Run scan job again with same post IDs
    c2 = process_scan_job(temp_db, job_id=992, channel_id="facebook", limit=5)
    total_after_second = temp_db.execute("SELECT COUNT(*) FROM social_leads WHERE channel_id = 'facebook'").fetchone()[0]

    assert c2 == 0 or total_after_second == total_after_first
