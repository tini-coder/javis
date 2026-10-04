"""DETERMINISTIC EVAL — LinkedIn keyword scan through a logged-in profile.

It used to call a `linkedin-scraper` MCP service on localhost:3000 that is not
part of this repo; every keyword scan failed with "connector offline".
"""

import pytest

from tini.services.scanners.base import LoginRequired
from tini.services.scanners.linkedin import LinkedInLoginRequired, LinkedInScanner, lead_from_post


def test_post_record_becomes_a_lead_with_its_permalink():
    lead = lead_from_post({
        "urn": "urn:li:activity:7381234567890123456",
        "author_name": "Lan Pham",
        "author_url": "https://www.linkedin.com/in/lanpham?miniProfileUrn=abc",
        "content": "Chúng tôi đang tìm đơn vị triển khai CRM cho 50 sales…see more",
    }, "crm")
    assert lead.external_post_id == "linkedin_7381234567890123456"
    assert lead.post_url == "https://www.linkedin.com/feed/update/urn:li:activity:7381234567890123456/"
    assert lead.author_profile_url == "https://www.linkedin.com/in/lanpham"
    assert lead.external_author_id == "lanpham"
    assert lead.content_snippet.endswith("50 sales")
    assert lead.raw_metadata["source_verified"] is True


def test_records_without_an_activity_id_or_text_are_dropped():
    assert lead_from_post({"urn": "urn:li:company:1", "content": "x"}, "crm") is None
    assert lead_from_post({"urn": "urn:li:activity:1", "content": ""}, "crm") is None


def test_logged_out_is_a_login_required_so_the_dashboard_opens_the_window():
    assert issubclass(LinkedInLoginRequired, LoginRequired)


def test_keyword_scan_needs_keywords():
    with pytest.raises(RuntimeError, match="từ khóa"):
        LinkedInScanner().scan_channel(keywords=[], source_urls=[], limit=10)
