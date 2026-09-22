"""Deterministic accuracy tests for the Threads scanner."""

from datetime import UTC, datetime

import pytest

from tests.fixtures.threads import THREADS_POST_HTML, THREADS_POST_WITH_EXPLICIT_ID_HTML
from tini.services.scanners.threads import ThreadsScanner

SOURCE_URL = "https://www.threads.net/@acme/post/post-123"


def test_threads_scanner_preserves_observed_source_fields():
    scanner = ThreadsScanner(fetcher=lambda url: THREADS_POST_HTML)

    leads = scanner.scan_channel(["marketing"], [SOURCE_URL], limit=5)

    assert len(leads) == 1
    lead = leads[0]
    assert lead.channel_id == "threads"
    assert lead.external_post_id == "threads_post-123"
    assert lead.external_author_id == "author-456"
    assert lead.author_name == "Nguyen Buyer"
    assert lead.author_profile_url.endswith("/@nguyenbuyer")
    assert lead.post_url == SOURCE_URL
    assert lead.content_snippet == "Cần tìm agency marketing cho chiến dịch tại Việt Nam."
    assert lead.posted_at == datetime(2026, 9, 20, 10, 0, tzinfo=UTC)
    assert lead.raw_metadata["source_verified"] is True
    assert lead.raw_metadata["matched_keyword"] == "marketing"


def test_threads_scanner_requires_source_and_never_generates_samples():
    scanner = ThreadsScanner(
        fetcher=lambda url: THREADS_POST_HTML,
        searcher=lambda query, limit: (_ for _ in ()).throw(RuntimeError("provider unavailable")),
    )

    with pytest.raises(RuntimeError, match="browser profile đã đăng nhập"):
        scanner.scan_channel(["marketing"], [], limit=5)


def test_threads_scanner_filters_on_observed_text_and_deduplicates():
    scanner = ThreadsScanner(fetcher=lambda url: THREADS_POST_HTML)
    urls = [SOURCE_URL, SOURCE_URL, "https://www.threads.net/@acme/post/post-123?duplicate=1"]

    leads = scanner.scan_channel(["CRM"], urls, limit=5)
    assert leads == []

    leads = scanner.scan_channel(["marketing"], urls, limit=5)
    assert len(leads) == 1


def test_threads_scanner_skips_invalid_sources_and_reports_partial_state():
    sources = {
        SOURCE_URL: THREADS_POST_HTML,
        "https://www.threads.net/@acme/profile": "<meta property=\"og:description\" content=\"marketing\">",
    }
    scanner = ThreadsScanner(fetcher=lambda url: sources[url])

    leads = scanner.scan_channel(["marketing"], list(sources), limit=5)

    assert len(leads) == 1
    assert scanner.last_errors
    assert scanner.last_scan_diagnostics == ["Threads: skipped 1 invalid or unavailable source(s)"]


def test_threads_scanner_uses_provider_post_id_when_url_id_is_opaque():
    scanner = ThreadsScanner(fetcher=lambda url: THREADS_POST_WITH_EXPLICIT_ID_HTML)

    leads = scanner.scan_channel(["marketing"], ["https://www.threads.net/@acme/post/opaque"], limit=1)

    assert leads[0].external_post_id == "threads_post-explicit-789"


def test_threads_scanner_searches_authorized_opencli_session_by_keyword():
    scanner = ThreadsScanner(searcher=lambda query, limit: [{
        "id": "search-123",
        "url": "https://www.threads.net/@acme/post/search-123",
        "text": "Cần tìm agency marketing",
        "author_name": "Observed Buyer",
    }])

    leads = scanner.scan_channel(["marketing"], [], limit=5)

    assert len(leads) == 1
    assert leads[0].external_post_id == "threads_search-123"
    assert leads[0].raw_metadata["provider"] == "threads_opencli"


def test_threads_scanner_reports_opencli_failure_without_fabricating_leads():
    scanner = ThreadsScanner(searcher=lambda query, limit: (_ for _ in ()).throw(RuntimeError("login required")))

    with pytest.raises(RuntimeError, match="browser profile đã đăng nhập"):
        scanner.scan_channel(["marketing"], [], limit=5)
