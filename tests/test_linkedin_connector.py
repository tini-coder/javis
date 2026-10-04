"""Regression tests for LinkedIn MCP connector failures."""

import subprocess

import pytest

from tini.services.scanners.linkedin import LinkedInScanner, _search_people


def test_linkedin_connector_offline_error_explains_how_to_recover(monkeypatch):
    def offline_mcporter(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=1,
            stdout="",
            stderr=(
                "marketing: [mcporter] linkedin-scraper appears offline "
                "(SSE error: TypeError: fetch failed: connect ECONNREFUSED 127.0.0.1:3000)"
            ),
        )

    monkeypatch.setattr("tini.services.scanners.linkedin.subprocess.run", offline_mcporter)
    scanner = LinkedInScanner(searcher=_search_people)

    with pytest.raises(RuntimeError, match="Hãy khởi động service linkedin-scraper"):
        scanner.scan_channel(keywords=["marketing"], source_urls=[])
